import json
import re
import uuid
from datetime import timedelta
from fastapi import APIRouter, Depends, Request, status, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from sqlalchemy import text
from jose import jwt

from app import models
from app.database import get_db
from app.core.config import settings
from app.core.timezone import agora_br
from ._shared import logger, templates, validar_documento

router = APIRouter()

@router.get("/acesso/{protocolo_id}", response_class=HTMLResponse)
async def acesso_magico(
    request: Request,
    protocolo_id: str,
    db: Session = Depends(get_db)
):
    """
    Link Mágico: Recebe o ID do protocolo do e-mail, identifica o cliente,
    marca como lido, e faz auto-login redirecionando para o documento.
    """
    # Bypass RLS porque não temos tenant ainda
    db.info["bypass_rls"] = True
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    try:
        prot_uuid = uuid.UUID(protocolo_id)
    except Exception:
        # Tenta buscar pelo código PRT- se não for UUID
        protocolo = db.query(models.Protocolo).filter(models.Protocolo.protocolo == protocolo_id).first()
    else:
        protocolo = db.query(models.Protocolo).filter(models.Protocolo.id == prot_uuid).first()

    if not protocolo:
        return HTMLResponse("<h1>Link inválido ou expirado.</h1>", status_code=404)

    cliente_nome = protocolo.cliente
    tenant_id_str = str(protocolo.tenant_id)
    prot_id = protocolo.id
    email_usuario = protocolo.email or ""

    # Marca como lido se ainda não estiver
    if not protocolo.conf_recto:
        protocolo.conf_recto = agora_br()
        db.commit()

    # Tenta preservar a sessão de admin (sub) caso o dono do sistema esteja testando o portal
    token_atual = request.cookies.get("__session")
    admin_sub = None
    if token_atual:
        try:
            payload = jwt.decode(token_atual, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
            admin_sub = payload.get("sub")
        except Exception:
            pass

    # Gera token de sessão do cliente
    expires = timedelta(days=30)
    expire = agora_br() + expires
    token_data = {"exp": expire, "cliente": cliente_nome, "tenant_id": tenant_id_str, "email_usuario": email_usuario, "magic_link": True}
    
    if admin_sub:
        token_data["sub"] = admin_sub

    token = jwt.encode(token_data, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    response = RedirectResponse(url=f"/portal/documento/{prot_id}", status_code=status.HTTP_302_FOUND)
    response.set_cookie(
        key="__session",
        value=token,
        httponly=True,
        max_age=30 * 24 * 60 * 60,
        samesite="lax",
        secure=True
    )
    return response


@router.get("/portal/login", response_class=HTMLResponse)
async def portal_login(request: Request):
    return templates.TemplateResponse(request, "portal/login.html", {"request": request})


@router.post("/portal/auth", response_class=HTMLResponse)
async def portal_auth(
    request: Request,
    documento: str = Form(...),
    email: str = Form(...),
    chave: str = Form(...),
    db: Session = Depends(get_db)
):
    try:
        limpo = validar_documento(documento)
    except ValueError:
        return templates.TemplateResponse(
            request,
            "portal/login.html",
            {"request": request, "erro": "Documento (CPF ou CNPJ) invalido.", "documento": documento},
            status_code=status.HTTP_400_BAD_REQUEST
        )

    ip = request.client.host if request.client else "0.0.0.0"
    limite_tempo = agora_br() - timedelta(minutes=15)
    
    try:
        from app.models.tentativa_login import TentativaLogin
        db.query(TentativaLogin).filter(TentativaLogin.attempt_time < limite_tempo).delete()
        db.commit()
    except Exception as e:
        logger.error(f"Erro ao limpar tentativas antigas: {e}")

    try:
        failed_count = db.query(TentativaLogin).filter(
            TentativaLogin.ip_address == ip,
            TentativaLogin.attempt_time >= limite_tempo
        ).count()
        if failed_count >= 5:
            return templates.TemplateResponse(
                request,
                "portal/login.html",
                {"request": request, "erro": "Muitas tentativas falhas. Acesso bloqueado por 15 minutos.", "documento": documento},
                status_code=status.HTTP_429_TOO_MANY_REQUESTS
            )
    except Exception as e:
        logger.error(f"Erro ao contar tentativas falhas: {e}")

    def registrar_falha():
        try:
            nova_tentativa = TentativaLogin(
                ip_address=ip,
                documento=limpo,
                attempt_time=agora_br()
            )
            db.add(nova_tentativa)
            db.commit()
        except Exception as e:
            logger.error(f"Erro ao persistir falha no login: {e}")

    db.info["bypass_rls"] = True
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    padded_input = limpo.zfill(11) if len(limpo) == 11 else limpo.zfill(14)
    clientes = db.query(models.Cliente).filter(models.Cliente.status == 'ATIVO').all()
    cliente = None
    for c in clientes:
        if not c.cnpj:
            continue
        c_clean = re.sub(r'[^0-9]', '', c.cnpj)
        if not c_clean:
            continue
        c_padded = c_clean.zfill(11) if len(c_clean) <= 11 else c_clean.zfill(14)
        if c_padded == padded_input:
            cliente = c
            break

    email_limpo = email.strip().lower()

    try:
        chaves_map = json.loads(cliente.chaves_acesso) if cliente.chaves_acesso else {}
    except Exception:
        chaves_map = {}

    chave_data = chaves_map.get(email_limpo)

    if not cliente or not chave_data:
        registrar_falha()
        return templates.TemplateResponse(
            request,
            "portal/login.html",
            {"request": request, "erro": "Dados de acesso incorretos.", "documento": documento, "email": email},
            status_code=status.HTTP_401_UNAUTHORIZED
        )

    from app.core.security import verify_password
    if not verify_password(chave.strip(), chave_data["hash"]):
        registrar_falha()
        return templates.TemplateResponse(
            request,
            "portal/login.html",
            {"request": request, "erro": "Dados de acesso incorretos.", "documento": documento, "email": email},
            status_code=status.HTTP_401_UNAUTHORIZED
        )

    cliente_nome = cliente.cliente
    cliente_tenant = str(cliente.tenant_id)
    cliente_id = str(cliente.id)

    try:
        db.query(TentativaLogin).filter(TentativaLogin.ip_address == ip).delete()
        db.commit()
    except Exception as e:
        logger.error(f"Erro ao limpar tentativas falhas: {e}")

    expires = timedelta(days=30)
    expire = agora_br() + expires
    token_data = {
        "exp": expire,
        "cliente": cliente_nome,
        "cliente_id": cliente_id,
        "tenant_id": cliente_tenant,
        "email_usuario": email_limpo
    }

    token_atual = request.cookies.get("__session")
    if token_atual:
        try:
            payload = jwt.decode(token_atual, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
            admin_sub = payload.get("sub")
            if admin_sub:
                token_data["sub"] = admin_sub
        except Exception:
            pass

    token = jwt.encode(token_data, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    response = RedirectResponse(url="/portal", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key="__session",
        value=token,
        httponly=True,
        max_age=30 * 24 * 60 * 60,
        samesite="lax",
        secure=True
    )
    return response


@router.get("/portal/logout")
async def portal_logout():
    response = RedirectResponse(url="/portal/login", status_code=status.HTTP_302_FOUND)
    response.delete_cookie(key="__session")
    return response
