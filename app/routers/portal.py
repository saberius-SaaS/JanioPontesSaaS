from app.core.timezone import agora_br, formatar_brasilia, BRT as _tz_brasilia
from fastapi import APIRouter, Depends, Request, HTTPException, status, Form, File, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import timedelta, timezone
from jose import jwt
import logging
import re

from app import models
from app.database import get_db
from app.api.deps import require_cliente_login, require_admin
from app.core.config import settings

logger = logging.getLogger(__name__)
router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia
templates.env.globals["max"] = max
templates.env.globals["min"] = min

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

    import uuid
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

def validar_documento(doc: str) -> str:
    """Valida CPF (11 digitos) ou CNPJ (14 digitos) e retorna apenas os digitos."""
    limpo = re.sub(r'[^0-9]', '', doc)
    if len(limpo) == 11:
        if limpo == limpo[0] * 11:
            raise ValueError("CPF invalido")
        soma = sum(int(limpo[i]) * (10 - i) for i in range(9))
        d1 = (soma * 10) % 11
        if d1 >= 10:
            d1 = 0
        if int(limpo[9]) != d1:
            raise ValueError("CPF invalido")
        soma = sum(int(limpo[i]) * (11 - i) for i in range(10))
        d2 = (soma * 10) % 11
        if d2 >= 10:
            d2 = 0
        if int(limpo[10]) != d2:
            raise ValueError("CPF invalido")
        return limpo
    elif len(limpo) == 14:
        if limpo == limpo[0] * 14:
            raise ValueError("CNPJ invalido")
        pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        soma = sum(int(limpo[i]) * pesos1[i] for i in range(12))
        d1 = 11 - (soma % 11)
        if d1 >= 10:
            d1 = 0
        if int(limpo[12]) != d1:
            raise ValueError("CNPJ invalido")
        pesos2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        soma = sum(int(limpo[i]) * pesos2[i] for i in range(13))
        d2 = 11 - (soma % 11)
        if d2 >= 10:
            d2 = 0
        if int(limpo[13]) != d2:
            raise ValueError("CNPJ invalido")
        return limpo
    else:
        raise ValueError("Documento invalido")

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
        import json
        chaves_map = json.loads(cliente.chaves_acesso) if cliente.chaves_acesso else {}
    except:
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
            from jose import jwt
            payload = jwt.decode(token_atual, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
            admin_sub = payload.get("sub")
            if admin_sub:
                token_data["sub"] = admin_sub
        except Exception:
            pass

    from jose import jwt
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

@router.get("/portal", response_class=HTMLResponse)
async def portal_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    cliente_nome = cliente_data["cliente"]
    tenant_id = cliente_data["tenant_id"]
    email_usuario = cliente_data.get("email_usuario", "")

    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    cliente_id = cliente_data["cliente_id"]
    import uuid
    try:
        cliente_id_uuid = uuid.UUID(str(cliente_id))
    except Exception:
        cliente_id_uuid = cliente_id
    # Buscar protocolos recentes (até 50 para uma timeline legal)
    query = db.query(models.Protocolo).filter(
        models.Protocolo.cliente_id == cliente_id_uuid
    )
    if email_usuario:
        query = query.filter(models.Protocolo.email.ilike(f"%{email_usuario}%"))
    protocolos_db = query.order_by(models.Protocolo.data.desc()).limit(50).all()

    import re
    from collections import defaultdict

    meses_grupos = defaultdict(list)

    # Buscar período (mes_ano) das tarefas vinculadas (batch para evitar N+1)
    id_tarefas = [p.id_tarefa for p in protocolos_db if p.id_tarefa]
    mes_ano_lookup = {}
    if id_tarefas:
        tarefas_ref = db.query(models.Tarefa.id_controle, models.Tarefa.mes_ano).filter(
            models.Tarefa.id_controle.in_(id_tarefas)
        ).all()
        mes_ano_lookup = {t.id_controle: t.mes_ano for t in tarefas_ref}
        missing = [idt for idt in id_tarefas if idt not in mes_ano_lookup]
        if missing:
            hist_ref = db.query(models.HistoricoTarefa.id_controle, models.HistoricoTarefa.mes_ano).filter(
                models.HistoricoTarefa.id_controle.in_(missing)
            ).all()
            for h in hist_ref:
                mes_ano_lookup[h.id_controle] = h.mes_ano
    
    # Dicionário manual de meses em PT-BR para evitar problemas de locale no servidor
    meses_pt = {
        1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
        5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
        9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro"
    }

    for p in protocolos_db:
        acao_tipo = (p.acao or "").upper()
        
        # 1. Bloquear ações estritamente internas (justificativas, auditorias)
        if acao_tipo in ["ARQUIVAR", "AUDITAR"]:
            continue

        link_bruto = p.link_arquivo or ""
        base_link = re.sub(r'\[.*?\]', '', link_bruto).strip()
        links = [l.strip() for l in base_link.split(' | ') if l.strip().startswith('http')]
        
        # 2. Se não for comunicado e não tiver link de arquivo, é apenas uma baixa justificada antiga/sem arquivo
        if acao_tipo != "COMUNICAR" and len(links) == 0:
            continue
        
        # Pega a data real de criação e converte para UTC-3 (Brasília)
        dt = p.data
        if dt and dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if dt:
            dt = dt.astimezone(_tz_brasilia)
            mes_nome = meses_pt.get(dt.month, "")
            grupo_nome = f"{mes_nome} de {dt.year}"
        else:
            grupo_nome = "Anteriores"

        # Dados da ação e mensagem para COMUNICAR
        if acao_tipo == "COMUNICAR":
            mensagem_texto = p.link_arquivo.strip() if p.link_arquivo else ""
        else:
            mensagem_texto = ""

        # Criar um dicionário com os dados formatados
        import urllib.parse
        safe_links = [f"/portal/download?url={urllib.parse.quote(l)}&prot={p.id}" for l in links]
        
        p_dict = {
            "id": p.id,
            "protocolo": p.protocolo,
            "obrigacao": p.obrigacao,
            "data_obj": dt,
            "lido": bool(p.conf_recto),
            "links": safe_links,
            "has_pdf": len(links) > 0 and any(".pdf" in l.lower() for l in links),
            "first_url": safe_links[0] if safe_links else None,
            "mes_ano": mes_ano_lookup.get(p.id_tarefa, ""),
            "acao": acao_tipo,
            "mensagem": mensagem_texto,
        }
        meses_grupos[grupo_nome].append(p_dict)

    return templates.TemplateResponse(request, "portal/dashboard.html", {
        "request": request,
        "cliente": cliente_nome,
        "meses_grupos": dict(meses_grupos)
    })

@router.get("/portal/documento/{id}", response_class=HTMLResponse)
async def portal_documento(
    request: Request,
    id: str,
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    cliente_nome = cliente_data["cliente"]
    tenant_id = cliente_data["tenant_id"]
    email_usuario = cliente_data.get("email_usuario", "")

    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    cliente_id = cliente_data["cliente_id"]
    query = db.query(models.Protocolo).filter(
        models.Protocolo.id == id,
        models.Protocolo.cliente_id == cliente_id
    )
    if email_usuario:
        query = query.filter(models.Protocolo.email.ilike(f"%{email_usuario}%"))
    protocolo = query.first()

    if not protocolo:
        raise HTTPException(status_code=404, detail="Documento não encontrado")
    if not protocolo.conf_recto:
        protocolo.conf_recto = agora_br()
        db.commit()

    # Extrair os links anexos (se hover mais de um, separados por ' | ')
    import re
    import urllib.parse
    link_bruto = protocolo.link_arquivo or ""
    base_link = re.sub(r'\[.*?\]', '', link_bruto).strip()
    links_orig = [l.strip() for l in base_link.split(' | ') if l.strip().startswith('http')]
    links = [f"/portal/download?url={urllib.parse.quote(l)}&prot={protocolo.id}" for l in links_orig]

    return templates.TemplateResponse(request, "portal/documento.html", {
        "request": request,
        "cliente": cliente_nome,
        "protocolo": protocolo,
        "links": links
    })

@router.get("/portal/logout")
async def portal_logout():
    response = RedirectResponse(url="/portal/login", status_code=status.HTTP_302_FOUND)
    response.delete_cookie(key="__session")
    return response

@router.get("/portal/download")
async def portal_download(url: str, request: Request, prot: str = None, db: Session = Depends(get_db)):
    from app.api.deps import get_cliente_from_cookie, get_user_from_cookie
    cliente_data = get_cliente_from_cookie(request)
    if not cliente_data:
        user = get_user_from_cookie(request, db)
        if not user or (user.nivel != "ADMIN" and user.nivel != "MASTER"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso negado para download.")
    elif prot:
        try:
            p_obj = db.query(models.Protocolo).filter(models.Protocolo.id == prot, models.Protocolo.conf_recto == None).first()
            if p_obj:
                p_obj.conf_recto = agora_br()
                db.commit()
        except Exception:
            pass
    from app.core.storage_service import storage_service
    return RedirectResponse(url=storage_service.refresh_signed_url(url), status_code=status.HTTP_302_FOUND)

@router.get("/portal/solicitacoes", response_class=HTMLResponse)
async def portal_solicitacoes_list(
    request: Request,
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    cliente_nome = cliente_data["cliente"]
    tenant_id = cliente_data["tenant_id"]
    email_usuario = cliente_data.get("email_usuario", "")

    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    cliente_id = cliente_data["cliente_id"]
    query = db.query(models.Solicitacao).filter(
        models.Solicitacao.cliente_id == cliente_id
    )
    if email_usuario:
        query = query.filter(models.Solicitacao.email.ilike(f"%{email_usuario}%"))
    solicitacoes = query.order_by(models.Solicitacao.data.desc()).all()

    return templates.TemplateResponse(request, "portal/solicitacoes.html", {
        "request": request,
        "cliente": cliente_nome,
        "solicitacoes": solicitacoes
    })

@router.get("/portal/solicitacoes/{id_legado}", response_class=HTMLResponse)
async def portal_solicitacao_view(
    request: Request,
    id_legado: str,
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    cliente_nome = cliente_data["cliente"]
    tenant_id = cliente_data["tenant_id"]
    email_usuario = cliente_data.get("email_usuario", "")

    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    cliente_id = cliente_data["cliente_id"]
    query = db.query(models.Solicitacao).filter(
        models.Solicitacao.id_legado == id_legado,
        models.Solicitacao.cliente_id == cliente_id
    )
    if email_usuario:
        query = query.filter(models.Solicitacao.email.ilike(f"%{email_usuario}%"))
    solic = query.first()

    if not solic:
        raise HTTPException(status_code=404, detail="Solicitação não encontrada")

    return templates.TemplateResponse(request, "portal/solicitacao_view.html", {
        "request": request,
        "cliente": cliente_nome,
        "solicitacao": solic,
        "sucesso": False
    })

@router.post("/portal/solicitacoes/{id_legado}", response_class=HTMLResponse)
async def portal_solicitacao_reply(
    request: Request,
    id_legado: str,
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    """
    Quando o cliente responde a solicitação pelo portal.
    Para reaproveitar o upload e email do backend, faremos um form submission simples
    semelhante à rota pública, mas redirecionando de volta ao portal.
    """
    from app.core.storage_service import storage_service
    
    # Process the form data explicitly because this is inside a POST function 
    # that doesn't use the typical Form/File injections directly due to being a manual route handler.
    # Actually, let's just use request.form()
    form = await request.form()
    mensagem = form.get("mensagem")
    arquivo = form.get("arquivo") # Type UploadFile if present
    
    cliente_nome = cliente_data["cliente"]
    tenant_id = cliente_data["tenant_id"]
    email_usuario = cliente_data.get("email_usuario", "")

    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    cliente_id = cliente_data["cliente_id"]
    query = db.query(models.Solicitacao).filter(
        models.Solicitacao.id_legado == id_legado,
        models.Solicitacao.cliente_id == cliente_id
    )
    if email_usuario:
        query = query.filter(models.Solicitacao.email.ilike(f"%{email_usuario}%"))
    solic = query.first()

    if not solic:
        raise HTTPException(status_code=404, detail="Solicitação não encontrada")

    link = None
    if arquivo and hasattr(arquivo, "filename") and arquivo.filename:
        link = await storage_service.upload_file(arquivo, cliente_nome=cliente_nome)

    solic.status = "ENTREGUE"
    solic.data_envio = agora_br()
    
    resposta_texto = ""
    if mensagem:
        resposta_texto += f"\n\n[RESPOSTA DO CLIENTE]: {mensagem}"
    if link:
        resposta_texto += f"\n[ARQUIVO ANEXADO]: {link}"
        
    solic.pedido = (solic.pedido or "") + resposta_texto
    db.commit()

    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass
    db.refresh(solic)

    # Como não temos background tasks instanciado diretamente, podemos usar chamadas await normais (ou ignorar email imediato).
    # O ideal seria injetar BackgroundTasks. Como não está na assinatura, vamos deixar apenas o log no banco por ora.
    
    return templates.TemplateResponse(request, "portal/solicitacao_view.html", {
        "request": request,
        "cliente": cliente_nome,
        "solicitacao": solic,
        "sucesso": True
    })

@router.get("/portal/repositorio", response_class=HTMLResponse)
async def portal_repositorio(
    request: Request,
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    cliente_nome = cliente_data["cliente"]
    tenant_id = cliente_data["tenant_id"]
    email_usuario = cliente_data.get("email_usuario", "")

    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    cliente_id = cliente_data["cliente_id"]
    cliente = db.query(models.Cliente).filter(
        models.Cliente.id == cliente_id
    ).first()

    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    magic_link = cliente_data.get("magic_link", False)

    acesso_negado = False
    if not magic_link:
        if not cliente.email_societario or not email_usuario:
            acesso_negado = True
        else:
            # Verifica se o email logado está no campo email_societario (que pode ter múltiplos emails separados por vírgula)
            emails_permitidos = [e.strip().lower() for e in cliente.email_societario.split(",")]
            if email_usuario.strip().lower() not in emails_permitidos:
                acesso_negado = True

    documentos_lista = []
    
    if not acesso_negado:
        # Busca documentos do Repositório Legal
        docs_rep = db.query(models.DocumentoRepositorioLegal).filter(
            models.DocumentoRepositorioLegal.cliente_id == cliente.id,
            models.DocumentoRepositorioLegal.arquivo_url.isnot(None)
        ).all()
        for d in docs_rep:
            documentos_lista.append({
                "nome": d.nome_documento,
                "tipo": "Documento Legal",
                "vencimento": None,
                "url": d.arquivo_url
            })

        # Busca Certificados Digitais (Apenas informativo)
        certificados = db.query(models.CertificadoDigital).filter(
            models.CertificadoDigital.cliente_id == cliente.id
        ).all()
        for c in certificados:
            documentos_lista.append({
                "nome": f"Certificado Digital - {c.tipo}",
                "tipo": "Certificado",
                "vencimento": c.vencimento.strftime("%d/%m/%Y") if c.vencimento else "Indeterminado",
                "url": None
            })

        # Busca Alvarás Sanitários
        alv_san = db.query(models.AlvaraSanitario).filter(
            models.AlvaraSanitario.cliente_id == cliente.id,
            models.AlvaraSanitario.arquivo_url.isnot(None)
        ).all()
        for d in alv_san:
            documentos_lista.append({
                "nome": "Alvará Sanitário",
                "tipo": "Alvará Sanitário",
                "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
                "url": d.arquivo_url
            })

        # Busca Licenças de Localização
        lic_loc = db.query(models.LicencaLocalizacao).filter(
            models.LicencaLocalizacao.cliente_id == cliente.id,
            models.LicencaLocalizacao.arquivo_url.isnot(None)
        ).all()
        for d in lic_loc:
            documentos_lista.append({
                "nome": "Licença/Localização",
                "tipo": "Licença/Localização",
                "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
                "url": d.arquivo_url
            })

        # Busca AVCBs
        avcbs = db.query(models.AVCB).filter(
            models.AVCB.cliente_id == cliente.id,
            models.AVCB.arquivo_url.isnot(None)
        ).all()
        for d in avcbs:
            documentos_lista.append({
                "nome": "AVCB",
                "tipo": "AVCB",
                "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
                "url": d.arquivo_url
            })

        # Busca Inscrições Municipais
        insc = db.query(models.InscricaoMunicipal).filter(
            models.InscricaoMunicipal.cliente_id == cliente.id,
            models.InscricaoMunicipal.arquivo_url.isnot(None)
        ).all()
        for d in insc:
            documentos_lista.append({
                "nome": "Inscrição Municipal",
                "tipo": "Inscrição Municipal",
                "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
                "url": d.arquivo_url
            })

        # Ordenar por nome (case insensitive)
        documentos_lista.sort(key=lambda x: x["nome"].lower())

    return templates.TemplateResponse(request, "portal/repositorio.html", {
        "request": request,
        "cliente": cliente_nome,
        "acesso_negado": acesso_negado,
        "documentos": documentos_lista
    })

@router.get("/portal/analise-financeira", response_class=HTMLResponse)
async def portal_analise_financeira(
    request: Request,
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    cliente_nome = cliente_data["cliente"]
    tenant_id = cliente_data["tenant_id"]
    email_usuario = cliente_data.get("email_usuario", "")


    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    cliente_id = cliente_data["cliente_id"]
    cliente = db.query(models.Cliente).filter(
        models.Cliente.id == cliente_id
    ).first()

    magic_link = cliente_data.get("magic_link", False)
    acesso_negado = False
    if not magic_link:
        if not cliente or not cliente.email_acesso_sensivel or not email_usuario:
            acesso_negado = True
        else:
            emails_permitidos = [e.strip().lower() for e in cliente.email_acesso_sensivel.split(",")]
            if email_usuario.strip().lower() not in emails_permitidos:
                acesso_negado = True

    if acesso_negado:
        return templates.TemplateResponse(request, "portal/analise_financeira.html", {
            "request": request,
            "cliente": cliente_nome,
            "acesso_negado": True,
            "dados_grafico": None
        })

    # Busca balancetes do cliente
    from app.models import BalanceteAnalise
    balancetes = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.cliente_id == cliente_id,
        BalanceteAnalise.disponibilizado_cliente == True
    ).order_by(BalanceteAnalise.mes_ano.asc()).all()

    if not balancetes:
        return templates.TemplateResponse(request, "portal/analise_financeira.html", {
            "request": request,
            "cliente": cliente_nome,
            "dados": [],
            "ultimo": None,
            "resumo_ia": "<p>Nenhuma análise contábil disponível ainda.</p>"
        })

    ultimo = balancetes[-1]
    resumo_ia = ultimo.resumo_ia if ultimo.resumo_ia else ""

    labels = [b.mes_ano for b in balancetes]

    # Dados para gráficos e tabelas dos 3 pilares
    dados_financeiro = {
        "labels": labels,
        "caixa": [float(b.saldo_caixa) for b in balancetes],
        "ativo_circ": [float(b.ativo_circulante) for b in balancetes],
        "passivo_circ": [float(b.passivo_circulante) for b in balancetes],
        "patrimonio": [float(b.patrimonio_liquido) for b in balancetes],
        "liquidez": [float(b.liquidez_corrente) if b.liquidez_corrente else 0 for b in balancetes],
        "ccl": [float(b.ativo_circulante) - float(b.passivo_circulante) for b in balancetes],
        "liq_geral": [(float(b.ativo_circulante) + float(b.ativo_nao_circulante)) / (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) if (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) > 0 else 0 for b in balancetes],
        "endividamento": [(float(b.passivo_circulante) + float(b.passivo_nao_circulante)) / float(b.patrimonio_liquido) * 100 if float(b.patrimonio_liquido) > 0 else 0 for b in balancetes],
        "comp_endividamento": [float(b.passivo_circulante) / (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) * 100 if (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) > 0 else 0 for b in balancetes],
    }

    dados_economico = {
        "labels": labels,
        "receita": [float(b.receita_bruta) for b in balancetes],
        "ebitda": [float(b.ebitda) if b.ebitda else 0 for b in balancetes],
        "lucro": [float(b.lucro_liquido) for b in balancetes],
        "margem": [round(float(b.margem_ebitda) * 100, 2) if b.margem_ebitda else 0 for b in balancetes],
        "resultado_fin": [float(b.resultado_financeiro) for b in balancetes],
        "margem_liquida": [float(b.lucro_liquido) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "roe": [float(b.lucro_liquido) / float(b.patrimonio_liquido) * 100 if float(b.patrimonio_liquido) > 0 else 0 for b in balancetes],
        "roa": [float(b.lucro_liquido) / (float(b.ativo_circulante) + float(b.ativo_nao_circulante)) * 100 if (float(b.ativo_circulante) + float(b.ativo_nao_circulante)) > 0 else 0 for b in balancetes],
    }

    dados_operacional = {
        "labels": labels,
        "receita": [float(b.receita_bruta) for b in balancetes],
        "impostos": [float(b.deducoes_impostos) for b in balancetes],
        "cmv": [float(b.cmv) for b in balancetes],
        "desp_oper": [float(b.despesas_operacionais) for b in balancetes],
        "desp_pessoal": [float(b.despesas_pessoal) for b in balancetes],
        "deprec": [float(b.depreciacao_amortizacao) for b in balancetes],
        "margem_contrib": [(float(b.receita_bruta) - float(b.deducoes_impostos) - float(b.cmv)) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "peso_trib": [float(b.deducoes_impostos) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "rep_pessoal": [float(b.despesas_pessoal) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "runway": [float(b.saldo_caixa) / (float(b.despesas_operacionais) + float(b.despesas_pessoal)) if (float(b.despesas_operacionais) + float(b.despesas_pessoal)) > 0 else 0 for b in balancetes],
    }

    # Tabela comparativa completa (mais recente primeiro)
    tabela = []
    for b in reversed(balancetes):
        rec = float(b.receita_bruta)
        desp_total = float(b.despesas_operacionais) + float(b.despesas_pessoal) + float(b.cmv) + float(b.deducoes_impostos)
        ativo_total = float(b.ativo_circulante) + float(b.ativo_nao_circulante)
        passivo_total = float(b.passivo_circulante) + float(b.passivo_nao_circulante)
        patrimonio = float(b.patrimonio_liquido)
        lucro = float(b.lucro_liquido)
        
        tabela.append({
            "mes_ano": b.mes_ano,
            "receita": rec,
            "cmv": float(b.cmv),
            "impostos": float(b.deducoes_impostos),
            "desp_oper": float(b.despesas_operacionais),
            "desp_pessoal": float(b.despesas_pessoal),
            "ebitda": float(b.ebitda) if b.ebitda else 0,
            "margem_ebitda": float(b.margem_ebitda) if b.margem_ebitda else 0,
            "lucro": lucro,
            "caixa": float(b.saldo_caixa),
            "ativo_circ": float(b.ativo_circulante),
            "passivo_circ": float(b.passivo_circulante),
            "patrimonio": patrimonio,
            "liquidez": float(b.liquidez_corrente) if b.liquidez_corrente else 0,
            "comprometimento": round((desp_total / rec * 100), 1) if rec else 0,
            "ccl": float(b.ativo_circulante) - float(b.passivo_circulante),
            "liq_geral": ativo_total / passivo_total if passivo_total > 0 else 0,
            "endividamento": (passivo_total / patrimonio * 100) if patrimonio > 0 else 0,
            "comp_endividamento": (float(b.passivo_circulante) / passivo_total * 100) if passivo_total > 0 else 0,
            "margem_liquida": (lucro / rec * 100) if rec > 0 else 0,
            "roe": (lucro / patrimonio * 100) if patrimonio > 0 else 0,
            "roa": (lucro / ativo_total * 100) if ativo_total > 0 else 0,
            "margem_contrib": ((rec - float(b.deducoes_impostos) - float(b.cmv)) / rec * 100) if rec > 0 else 0,
            "peso_trib": (float(b.deducoes_impostos) / rec * 100) if rec > 0 else 0,
            "rep_pessoal": (float(b.despesas_pessoal) / rec * 100) if rec > 0 else 0,
            "runway": float(b.saldo_caixa) / (float(b.despesas_operacionais) + float(b.despesas_pessoal)) if (float(b.despesas_operacionais) + float(b.despesas_pessoal)) > 0 else 0,
        })

    # KPIs do último período
    ult_rec = float(ultimo.receita_bruta)
    ult_desp = float(ultimo.despesas_operacionais) + float(ultimo.despesas_pessoal)
    kpis = {
        "mes_ano": ultimo.mes_ano,
        "receita": ult_rec,
        "ebitda": float(ultimo.ebitda) if ultimo.ebitda else 0,
        "lucro": float(ultimo.lucro_liquido),
        "margem": round(float(ultimo.margem_ebitda) * 100, 2) if ultimo.margem_ebitda else 0,
        "caixa": float(ultimo.saldo_caixa),
        "liquidez": float(ultimo.liquidez_corrente) if ultimo.liquidez_corrente else 0,
        "patrimonio": float(ultimo.patrimonio_liquido),
        "comprometimento": round((ult_desp / ult_rec * 100), 1) if ult_rec else 0,
    }

    return templates.TemplateResponse(request, "portal/analise_financeira.html", {
        "request": request,
        "cliente": cliente_nome,
        "kpis": kpis,
        "dados_financeiro": dados_financeiro,
        "dados_economico": dados_economico,
        "dados_operacional": dados_operacional,
        "tabela": tabela,
        "resumo_ia": resumo_ia
    })


# ==========================================
# Administrador - Visualização do Portal do Cliente
# ==========================================

@router.get("/portal/preview/{cliente_id}", response_class=HTMLResponse)
async def portal_preview_dashboard(
    request: Request,
    cliente_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    """
    Visualização do dashboard do portal do cliente pelo Administrador (modo leitura).
    """
    import uuid
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido")

    # Bypass RLS para buscar o cliente de qualquer tenant
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    cliente = db.query(models.Cliente).filter(models.Cliente.id == c_uuid).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    cliente_nome = cliente.cliente

    # Buscar protocolos recentes (mesmo comportamento do dashboard principal do portal)
    query = db.query(models.Protocolo).filter(
        models.Protocolo.cliente_id == cliente.id
    )
    protocolos_db = query.order_by(models.Protocolo.data.desc()).limit(50).all()

    import re
    from collections import defaultdict

    meses_grupos = defaultdict(list)

    # Buscar período (mes_ano) das tarefas vinculadas
    id_tarefas = [p.id_tarefa for p in protocolos_db if p.id_tarefa]
    mes_ano_lookup = {}
    if id_tarefas:
        tarefas_ref = db.query(models.Tarefa.id_controle, models.Tarefa.mes_ano).filter(
            models.Tarefa.id_controle.in_(id_tarefas)
        ).all()
        mes_ano_lookup = {t.id_controle: t.mes_ano for t in tarefas_ref}
        missing = [idt for idt in id_tarefas if idt not in mes_ano_lookup]
        if missing:
            hist_ref = db.query(models.HistoricoTarefa.id_controle, models.HistoricoTarefa.mes_ano).filter(
                models.HistoricoTarefa.id_controle.in_(missing)
            ).all()
            for h in hist_ref:
                mes_ano_lookup[h.id_controle] = h.mes_ano

    meses_pt = {
        1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
        5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
        9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro"
    }

    for p in protocolos_db:
        acao_tipo = (p.acao or "").upper()
        if acao_tipo in ["ARQUIVAR", "AUDITAR"]:
            continue

        link_bruto = p.link_arquivo or ""
        base_link = re.sub(r'\[.*?\]', '', link_bruto).strip()
        links = [l.strip() for l in base_link.split(' | ') if l.strip().startswith('http')]
        
        if acao_tipo != "COMUNICAR" and len(links) == 0:
            continue
        
        dt = p.data
        if dt and dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if dt:
            dt = dt.astimezone(_tz_brasilia)
            mes_nome = meses_pt.get(dt.month, "")
            grupo_nome = f"{mes_nome} de {dt.year}"
        else:
            grupo_nome = "Anteriores"

        if acao_tipo == "COMUNICAR":
            mensagem_texto = p.link_arquivo.strip() if p.link_arquivo else ""
        else:
            mensagem_texto = ""

        import urllib.parse
        safe_links = [f"/portal/download?url={urllib.parse.quote(l)}" for l in links]
        
        p_dict = {
            "id": p.id,
            "protocolo": p.protocolo,
            "obrigacao": p.obrigacao,
            "data_obj": dt,
            "lido": bool(p.conf_recto),
            "links": safe_links,
            "has_pdf": len(links) > 0 and any(".pdf" in l.lower() for l in links),
            "first_url": safe_links[0] if safe_links else None,
            "mes_ano": mes_ano_lookup.get(p.id_tarefa, ""),
            "acao": acao_tipo,
            "mensagem": mensagem_texto,
        }
        meses_grupos[grupo_nome].append(p_dict)

    return templates.TemplateResponse(request, "portal/dashboard.html", {
        "request": request,
        "cliente": cliente_nome,
        "meses_grupos": dict(meses_grupos),
        "preview_mode": True,
        "cliente_id": cliente_id
    })


@router.get("/portal/preview/{cliente_id}/repositorio", response_class=HTMLResponse)
async def portal_preview_repositorio(
    request: Request,
    cliente_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    """
    Visualização do repositório legal do portal do cliente pelo Administrador (modo leitura).
    """
    import uuid
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido")

    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    cliente = db.query(models.Cliente).filter(models.Cliente.id == c_uuid).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    documentos_lista = []

    # Busca documentos do Repositório Legal
    docs_rep = db.query(models.DocumentoRepositorioLegal).filter(
        models.DocumentoRepositorioLegal.cliente_id == cliente.id,
        models.DocumentoRepositorioLegal.arquivo_url.isnot(None)
    ).all()
    for d in docs_rep:
        documentos_lista.append({
            "nome": d.nome_documento,
            "tipo": "Documento Legal",
            "vencimento": None,
            "url": d.arquivo_url
        })

    # Busca Certificados Digitais
    certificados = db.query(models.CertificadoDigital).filter(
        models.CertificadoDigital.cliente_id == cliente.id
    ).all()
    for c in certificados:
        documentos_lista.append({
            "nome": f"Certificado Digital - {c.tipo}",
            "tipo": "Certificado",
            "vencimento": c.vencimento.strftime("%d/%m/%Y") if c.vencimento else "Indeterminado",
            "url": None
        })

    # Busca Alvarás Sanitários
    alv_san = db.query(models.AlvaraSanitario).filter(
        models.AlvaraSanitario.cliente_id == cliente.id,
        models.AlvaraSanitario.arquivo_url.isnot(None)
    ).all()
    for d in alv_san:
        documentos_lista.append({
            "nome": "Alvará Sanitário",
            "tipo": "Alvará Sanitário",
            "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
            "url": d.arquivo_url
        })

    # Busca Licenças de Localização
    lic_loc = db.query(models.LicencaLocalizacao).filter(
        models.LicencaLocalizacao.cliente_id == cliente.id,
        models.LicencaLocalizacao.arquivo_url.isnot(None)
    ).all()
    for d in lic_loc:
        documentos_lista.append({
            "nome": "Licença/Localização",
            "tipo": "Licença/Localização",
            "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
            "url": d.arquivo_url
        })

    # Busca AVCBs
    avcb = db.query(models.AVCB).filter(
        models.AVCB.cliente_id == cliente.id,
        models.AVCB.arquivo_url.isnot(None)
    ).all()
    for d in avcb:
        documentos_lista.append({
            "nome": "AVCB (Bombeiros)",
            "tipo": "AVCB",
            "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
            "url": d.arquivo_url
        })

    # Busca Inscrição Municipal
    insc_mun = db.query(models.InscricaoMunicipal).filter(
        models.InscricaoMunicipal.cliente_id == cliente.id,
        models.InscricaoMunicipal.arquivo_url.isnot(None)
    ).all()
    for d in insc_mun:
        documentos_lista.append({
            "nome": "Inscrição Municipal",
            "tipo": "Inscrição Municipal",
            "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
            "url": d.arquivo_url
        })

    return templates.TemplateResponse(request, "portal/repositorio.html", {
        "request": request,
        "cliente": cliente.cliente,
        "acesso_negado": False,
        "documentos": documentos_lista,
        "preview_mode": True,
        "cliente_id": cliente_id
    })


@router.get("/portal/preview/{cliente_id}/solicitacoes", response_class=HTMLResponse)
async def portal_preview_solicitacoes(
    request: Request,
    cliente_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    """
    Visualização da lista de solicitações do portal do cliente pelo Administrador (modo leitura).
    """
    import uuid
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido")

    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    cliente = db.query(models.Cliente).filter(models.Cliente.id == c_uuid).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    solicitacoes = db.query(models.Solicitacao).filter(
        models.Solicitacao.cliente_id == cliente.id
    ).order_by(models.Solicitacao.data.desc()).all()

    return templates.TemplateResponse(request, "portal/solicitacoes.html", {
        "request": request,
        "cliente": cliente.cliente,
        "solicitacoes": solicitacoes,
        "preview_mode": True,
        "cliente_id": cliente_id
    })


@router.get("/portal/preview/{cliente_id}/solicitacoes/{id_legado}", response_class=HTMLResponse)
async def portal_preview_solicitacao_view(
    request: Request,
    cliente_id: str,
    id_legado: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    """
    Visualização de uma solicitação específica do portal do cliente pelo Administrador (modo leitura).
    """
    import uuid
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido")

    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    cliente = db.query(models.Cliente).filter(models.Cliente.id == c_uuid).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    solic = db.query(models.Solicitacao).filter(
        models.Solicitacao.id_legado == id_legado,
        models.Solicitacao.cliente_id == cliente.id
    ).first()

    if not solic:
        raise HTTPException(status_code=404, detail="Solicitação não encontrada")

    return templates.TemplateResponse(request, "portal/solicitacao_view.html", {
        "request": request,
        "cliente": cliente.cliente,
        "solicitacao": solic,
        "sucesso": False,
        "preview_mode": True,
        "cliente_id": cliente_id
    })


@router.get("/portal/preview/{cliente_id}/analise-financeira", response_class=HTMLResponse)
async def portal_preview_analise_financeira(
    request: Request,
    cliente_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    """
    Visualização da análise financeira/contábil (CFO) do portal do cliente pelo Administrador (modo leitura).
    """
    import uuid
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido")

    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    cliente = db.query(models.Cliente).filter(models.Cliente.id == c_uuid).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    cliente_nome = cliente.cliente

    # Busca balancetes do cliente
    from app.models import BalanceteAnalise
    balancetes = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.cliente_id == cliente.id,
        BalanceteAnalise.disponibilizado_cliente == True
    ).order_by(BalanceteAnalise.mes_ano.asc()).all()

    if not balancetes:
        return templates.TemplateResponse(request, "portal/analise_financeira.html", {
            "request": request,
            "cliente": cliente_nome,
            "dados": [],
            "ultimo": None,
            "resumo_ia": "<p>Nenhuma análise contábil disponível ainda.</p>",
            "preview_mode": True,
            "cliente_id": cliente_id
        })

    ultimo = balancetes[-1]
    resumo_ia = ultimo.resumo_ia if ultimo.resumo_ia else ""

    labels = [b.mes_ano for b in balancetes]

    dados_financeiro = {
        "labels": labels,
        "caixa": [float(b.saldo_caixa) for b in balancetes],
        "ativo_circ": [float(b.ativo_circulante) for b in balancetes],
        "passivo_circ": [float(b.passivo_circulante) for b in balancetes],
        "patrimonio": [float(b.patrimonio_liquido) for b in balancetes],
        "liquidez": [float(b.liquidez_corrente) if b.liquidez_corrente else 0 for b in balancetes],
        "ccl": [float(b.ativo_circulante) - float(b.passivo_circulante) for b in balancetes],
        "liq_geral": [(float(b.ativo_circulante) + float(b.ativo_nao_circulante)) / (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) if (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) > 0 else 0 for b in balancetes],
        "endividamento": [(float(b.passivo_circulante) + float(b.passivo_nao_circulante)) / float(b.patrimonio_liquido) * 100 if float(b.patrimonio_liquido) > 0 else 0 for b in balancetes],
        "comp_endividamento": [float(b.passivo_circulante) / (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) * 100 if (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) > 0 else 0 for b in balancetes],
    }

    dados_economico = {
        "labels": labels,
        "receita": [float(b.receita_bruta) for b in balancetes],
        "ebitda": [float(b.ebitda) if b.ebitda else 0 for b in balancetes],
        "lucro": [float(b.lucro_liquido) for b in balancetes],
        "margem": [round(float(b.margem_ebitda) * 100, 2) if b.margem_ebitda else 0 for b in balancetes],
        "resultado_fin": [float(b.resultado_financeiro) for b in balancetes],
        "margem_liquida": [float(b.lucro_liquido) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "roe": [float(b.lucro_liquido) / float(b.patrimonio_liquido) * 100 if float(b.patrimonio_liquido) > 0 else 0 for b in balancetes],
        "roa": [float(b.lucro_liquido) / (float(b.ativo_circulante) + float(b.ativo_nao_circulante)) * 100 if (float(b.ativo_circulante) + float(b.ativo_nao_circulante)) > 0 else 0 for b in balancetes],
    }

    dados_operacional = {
        "labels": labels,
        "receita": [float(b.receita_bruta) for b in balancetes],
        "impostos": [float(b.deducoes_impostos) for b in balancetes],
        "cmv": [float(b.cmv) for b in balancetes],
        "desp_oper": [float(b.despesas_operacionais) for b in balancetes],
        "desp_pessoal": [float(b.despesas_pessoal) for b in balancetes],
        "deprec": [float(b.depreciacao_amortizacao) for b in balancetes],
        "margem_contrib": [(float(b.receita_bruta) - float(b.deducoes_impostos) - float(b.cmv)) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "peso_trib": [float(b.deducoes_impostos) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "rep_pessoal": [float(b.despesas_pessoal) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "runway": [float(b.saldo_caixa) / (float(b.despesas_operacionais) + float(b.despesas_pessoal)) if (float(b.despesas_operacionais) + float(b.despesas_pessoal)) > 0 else 0 for b in balancetes],
    }

    tabela = []
    for b in reversed(balancetes):
        rec = float(b.receita_bruta)
        desp_total = float(b.despesas_operacionais) + float(b.despesas_pessoal) + float(b.cmv) + float(b.deducoes_impostos)
        ativo_total = float(b.ativo_circulante) + float(b.ativo_nao_circulante)
        passivo_total = float(b.passivo_circulante) + float(b.passivo_nao_circulante)
        patrimonio = float(b.patrimonio_liquido)
        lucro = float(b.lucro_liquido)
        
        tabela.append({
            "mes_ano": b.mes_ano,
            "receita": rec,
            "cmv": float(b.cmv),
            "impostos": float(b.deducoes_impostos),
            "desp_oper": float(b.despesas_operacionais),
            "desp_pessoal": float(b.despesas_pessoal),
            "ebitda": float(b.ebitda) if b.ebitda else 0,
            "margem_ebitda": float(b.margem_ebitda) if b.margem_ebitda else 0,
            "lucro": lucro,
            "caixa": float(b.saldo_caixa),
            "ativo_circ": float(b.ativo_circulante),
            "passivo_circ": float(b.passivo_circulante),
            "patrimonio": patrimonio,
            "liquidez": float(b.liquidez_corrente) if b.liquidez_corrente else 0,
            "comprometimento": round((desp_total / rec * 100), 1) if rec else 0,
            "ccl": float(b.ativo_circulante) - float(b.passivo_circulante),
            "liq_geral": ativo_total / passivo_total if passivo_total > 0 else 0,
            "endividamento": (passivo_total / patrimonio * 100) if patrimonio > 0 else 0,
            "comp_endividamento": (float(b.passivo_circulante) / passivo_total * 100) if passivo_total > 0 else 0,
            "margem_liquida": (lucro / rec * 100) if rec > 0 else 0,
            "roe": (lucro / patrimonio * 100) if patrimonio > 0 else 0,
            "roa": (lucro / ativo_total * 100) if ativo_total > 0 else 0,
            "margem_contrib": ((rec - float(b.deducoes_impostos) - float(b.cmv)) / rec * 100) if rec > 0 else 0,
            "peso_trib": (float(b.deducoes_impostos) / rec * 100) if rec > 0 else 0,
            "rep_pessoal": (float(b.despesas_pessoal) / rec * 100) if rec > 0 else 0,
            "runway": float(b.saldo_caixa) / (float(b.despesas_operacionais) + float(b.despesas_pessoal)) if (float(b.despesas_operacionais) + float(b.despesas_pessoal)) > 0 else 0,
        })

    ult_rec = float(ultimo.receita_bruta)
    ult_desp = float(ultimo.despesas_operacionais) + float(ultimo.despesas_pessoal)
    kpis = {
        "mes_ano": ultimo.mes_ano,
        "receita": ult_rec,
        "ebitda": float(ultimo.ebitda) if ultimo.ebitda else 0,
        "lucro": float(ultimo.lucro_liquido),
        "margem": round(float(ultimo.margem_ebitda) * 100, 2) if ultimo.margem_ebitda else 0,
        "caixa": float(ultimo.saldo_caixa),
        "liquidez": float(ultimo.liquidez_corrente) if ultimo.liquidez_corrente else 0,
        "patrimonio": float(ultimo.patrimonio_liquido),
        "comprometimento": round((ult_desp / ult_rec * 100), 1) if ult_rec else 0,
    }

    return templates.TemplateResponse(request, "portal/analise_financeira.html", {
        "request": request,
        "cliente": cliente_nome,
        "kpis": kpis,
        "dados_financeiro": dados_financeiro,
        "dados_economico": dados_economico,
        "dados_operacional": dados_operacional,
        "tabela": tabela,
        "resumo_ia": resumo_ia,
        "preview_mode": True,
        "cliente_id": cliente_id
    })


# ─────────────────────────────────────────────
# Módulo Meu MEI & Caixa no Portal do Cliente
# ─────────────────────────────────────────────
@router.get("/portal/meu-mei", response_class=HTMLResponse)
async def portal_meu_mei(
    request: Request,
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    cliente_nome = cliente_data["cliente"]
    tenant_id = cliente_data["tenant_id"]
    cliente_id = cliente_data["cliente_id"]

    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    import uuid
    from decimal import Decimal
    from app.models.mei import MeiMovimentacaoCaixa
    from app.services.mei import MeiFaturamentoService, MeiIrpfService

    cliente_uuid = uuid.UUID(cliente_id) if isinstance(cliente_id, str) else cliente_id
    ano_vigente = agora_br().year

    # Controle e termômetro
    controle = MeiFaturamentoService.obter_ou_inicializar_controle(
        db=db,
        tenant_id=uuid.UUID(tenant_id) if isinstance(tenant_id, str) else tenant_id,
        cliente_id=cliente_uuid,
        ano_calendario=ano_vigente
    )

    # Últimas movimentações auditadas
    movimentacoes = db.query(MeiMovimentacaoCaixa).filter(
        MeiMovimentacaoCaixa.cliente_id == cliente_uuid,
        MeiMovimentacaoCaixa.conciliado.is_(True)
    ).order_by(MeiMovimentacaoCaixa.data_movimento.desc()).limit(15).all()

    # Conta pendências enviadas pelo cliente ainda não auditadas
    pendencias_count = db.query(MeiMovimentacaoCaixa).filter(
        MeiMovimentacaoCaixa.cliente_id == cliente_uuid,
        MeiMovimentacaoCaixa.conciliado.is_(False)
    ).count()

    # Demonstrativo IRPF
    irpf = MeiIrpfService.calcular_demonstrativo_irpf(
        receita_bruta_anual=controle.faturamento_acumulado,
        despesas_comprovadas=controle.despesas_acumuladas,
        tipo_atividade="SERVICO"
    )

    return templates.TemplateResponse(request, "portal/meu_mei.html", {
        "request": request,
        "cliente": cliente_nome,
        "cliente_id": str(cliente_id),
        "ano_vigente": ano_vigente,
        "controle": controle,
        "movimentacoes": movimentacoes,
        "pendencias_count": pendencias_count,
        "irpf": irpf,
        "preview_mode": False
    })


@router.get("/portal/preview/{cliente_id}/meu-mei", response_class=HTMLResponse)
async def portal_preview_meu_mei(
    request: Request,
    cliente_id: str,
    db: Session = Depends(get_db),
    admin_user: models.Usuario = Depends(require_admin)
):
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    import uuid
    from app.models.mei import MeiMovimentacaoCaixa
    from app.services.mei import MeiFaturamentoService, MeiIrpfService

    cliente_uuid = uuid.UUID(cliente_id)
    cliente_obj = db.query(models.Cliente).filter(models.Cliente.id == cliente_uuid).first()
    if not cliente_obj:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    ano_vigente = agora_br().year
    controle = MeiFaturamentoService.obter_ou_inicializar_controle(
        db=db,
        tenant_id=cliente_obj.tenant_id,
        cliente_id=cliente_uuid,
        ano_calendario=ano_vigente
    )

    movimentacoes = db.query(MeiMovimentacaoCaixa).filter(
        MeiMovimentacaoCaixa.cliente_id == cliente_uuid,
        MeiMovimentacaoCaixa.conciliado.is_(True)
    ).order_by(MeiMovimentacaoCaixa.data_movimento.desc()).limit(15).all()

    pendencias_count = db.query(MeiMovimentacaoCaixa).filter(
        MeiMovimentacaoCaixa.cliente_id == cliente_uuid,
        MeiMovimentacaoCaixa.conciliado.is_(False)
    ).count()

    irpf = MeiIrpfService.calcular_demonstrativo_irpf(
        receita_bruta_anual=controle.faturamento_acumulado,
        despesas_comprovadas=controle.despesas_acumuladas,
        tipo_atividade="SERVICO"
    )

    return templates.TemplateResponse(request, "portal/meu_mei.html", {
        "request": request,
        "cliente": cliente_obj.cliente,
        "cliente_id": str(cliente_id),
        "ano_vigente": ano_vigente,
        "controle": controle,
        "movimentacoes": movimentacoes,
        "pendencias_count": pendencias_count,
        "irpf": irpf,
        "preview_mode": True
    })


@router.post("/portal/meu-mei/upload-extrato")
async def portal_meu_mei_upload_extrato(
    request: Request,
    arquivo_extrato: UploadFile = File(...),
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    tenant_id = cliente_data["tenant_id"]
    cliente_id = cliente_data["cliente_id"]

    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    import uuid
    from decimal import Decimal
    import datetime
    from app.models.mei import MeiMovimentacaoCaixa
    from app.services.mei import MeiClassificacaoService

    cliente_uuid = uuid.UUID(cliente_id) if isinstance(cliente_id, str) else cliente_id
    tenant_uuid = uuid.UUID(tenant_id) if isinstance(tenant_id, str) else tenant_id

    conteudo = await arquivo_extrato.read()
    nome_arquivo = arquivo_extrato.filename or "extrato.ofx"

    if nome_arquivo.lower().endswith(".ofx"):
        texto_ofx = conteudo.decode("latin-1", errors="ignore")
        transacoes = re.findall(r"<STMTTRN>(.*?)</STMTTRN>", texto_ofx, re.DOTALL | re.IGNORECASE)

        for trn in transacoes:
            dt_match = re.search(r"<DTPOSTED>(\d{8})", trn, re.IGNORECASE)
            val_match = re.search(r"<TRNAMT>([\-\d\.,]+)", trn, re.IGNORECASE)
            memo_match = re.search(r"<(?:MEMO|NAME)>(.*)", trn, re.IGNORECASE)
            doc_match = re.search(r"<FITID>(.*)", trn, re.IGNORECASE)

            if not (dt_match and val_match):
                continue

            raw_dt = dt_match.group(1).strip()
            data_mov = datetime.date(int(raw_dt[0:4]), int(raw_dt[4:6]), int(raw_dt[6:8]))
            val_str = val_match.group(1).strip().replace(",", ".")
            try:
                val_num = Decimal(val_str)
            except Exception:
                continue

            tipo_bancario = "CREDITO" if val_num > Decimal("0.00") else "DEBITO"
            descricao = MeiClassificacaoService.sanitizar_descricao_ofx(memo_match.group(1) if memo_match else "Extrato enviado pelo cliente")
            doc_num = doc_match.group(1).strip() if doc_match else None

            classif = MeiClassificacaoService.classificar_transacao(
                descricao=descricao,
                valor=val_num,
                tipo_bancario=tipo_bancario
            )

            # Salva como conciliado=False para aguardar auditoria da contabilidade!
            mov = MeiMovimentacaoCaixa(
                tenant_id=tenant_uuid,
                cliente_id=cliente_uuid,
                data_movimento=data_mov,
                tipo=classif["tipo"],
                valor=abs(val_num),
                origem_receita=classif["origem_receita"],
                natureza_saida=classif["natureza_saida"],
                descricao=descricao,
                categoria=classif["categoria"],
                numero_documento=doc_num,
                origem_registro="PORTAL_CLIENTE",
                conciliado=False
            )
            db.add(mov)

        db.commit()
    else:
        # Registro placeholder para PDF enviado pelo cliente
        mov = MeiMovimentacaoCaixa(
            tenant_id=tenant_uuid,
            cliente_id=cliente_uuid,
            data_movimento=agora_br().date(),
            tipo="ENTRADA",
            valor=Decimal("0.00"),
            descricao=f"Extrato PDF enviado: {nome_arquivo}",
            categoria="Extrato em Auditoria",
            origem_registro="PORTAL_CLIENTE",
            conciliado=False
        )
        db.add(mov)
        db.commit()

    return RedirectResponse(url="/portal/meu-mei", status_code=status.HTTP_303_SEE_OTHER)


