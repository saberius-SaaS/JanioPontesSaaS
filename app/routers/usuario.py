from app.core.timezone import agora_br
from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from jose import jwt
from sqlalchemy.orm import Session
from uuid import UUID

from app import models
from app.database import get_db
from app.api.deps import require_admin, get_user_from_cookie
from datetime import date, timedelta
from sqlalchemy import func

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

@router.get("/usuarios", response_class=HTMLResponse)
async def list_usuarios_page(
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    usuarios = db.query(models.Usuario).order_by(models.Usuario.nome).all()
    hoje = date.today()
    inicio_mes = date(hoje.year, hoje.month, 1)

    telemetria_hoje = db.query(models.FrequenciaAcesso).filter(
        models.FrequenciaAcesso.tenant_id == current_user.tenant_id,
        models.FrequenciaAcesso.data == hoje
    ).all()
    map_hoje = {t.email: t.tempo_minutos for t in telemetria_hoje}

    telemetria_mes = db.query(
        models.FrequenciaAcesso.email,
        func.sum(models.FrequenciaAcesso.tempo_minutos).label('total_minutos')
    ).filter(
        models.FrequenciaAcesso.tenant_id == current_user.tenant_id,
        models.FrequenciaAcesso.data >= inicio_mes
    ).group_by(models.FrequenciaAcesso.email).all()
    map_mes = {t.email: t.total_minutos for t in telemetria_mes}

    agora = agora_br()
    limite_online = agora - timedelta(seconds=90)
    online_freqs = db.query(models.FrequenciaAcesso.email).filter(
        models.FrequenciaAcesso.tenant_id == current_user.tenant_id,
        models.FrequenciaAcesso.data == hoje,
        models.FrequenciaAcesso.atualizado_em >= limite_online
    ).all()
    online_set = {f.email for f in online_freqs}

    return templates.TemplateResponse(request, "usuarios.html", {
        "usuarios": usuarios,
        "map_hoje": map_hoje,
        "map_mes": map_mes,
        "online_set": online_set,
        "user": current_user
    })

@router.post("/telemetria/ping")
async def register_ping(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Heartbeat silencioso — NÃO usa require_login para evitar 307 redirect
    em cold starts do Cloud Run. Retorna JSON de erro em vez de redirecionar.
    """
    current_user = get_user_from_cookie(request, db)
    if not current_user:
        return {"status": "skip", "reason": "not_authenticated"}

    from datetime import date as d_date, datetime as dt_class, timezone as tz
    hoje = d_date.today()
    
    try:
        freq = db.query(models.FrequenciaAcesso).filter(
            models.FrequenciaAcesso.tenant_id == current_user.tenant_id,
            models.FrequenciaAcesso.email == current_user.email,
            models.FrequenciaAcesso.data == hoje
        ).first()
        
        if not freq:
            freq = models.FrequenciaAcesso(
                tenant_id=current_user.tenant_id,
                usuario_id=current_user.id,
                data=hoje,
                email=current_user.email,
                nome=current_user.nome,
                tempo_minutos=1,
                pings=1
            )
            db.add(freq)
        else:
            freq.tempo_minutos += 1
            freq.pings += 1
            
        freq.atualizado_em = dt_class.now(tz.utc)
        db.commit()

        # SLIDING SESSION: Renova o token e o cookie se o usuário estiver ativo
        from fastapi.responses import JSONResponse
        from app.core.config import settings
        from datetime import timedelta

        response = JSONResponse(content={"status": "ok"})
        
        # Preserva os dados do cliente caso o Admin também esteja logado no Portal do Cliente na mesma aba
        token_atual = request.cookies.get("__session")
        cliente = None
        portal_tenant = None
        portal_cliente_id = None
        portal_email = None
        portal_magic = None
        if token_atual:
            try:
                payload = jwt.decode(token_atual, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
                cliente = payload.get("cliente")
                portal_tenant = payload.get("tenant_id")
                portal_cliente_id = payload.get("cliente_id")
                portal_email = payload.get("email_usuario")
                portal_magic = payload.get("magic_link")
            except Exception:
                pass
        
        access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        
        # Recria o payload base com a nova expiração
        expire = dt_class.now(tz.utc) + access_token_expires
        token_data = {"exp": expire, "sub": str(current_user.id)}
        if cliente and portal_tenant:
            token_data["cliente"] = cliente
            token_data["tenant_id"] = portal_tenant
            if portal_cliente_id:
                token_data["cliente_id"] = portal_cliente_id
            if portal_email:
                token_data["email_usuario"] = portal_email
            if portal_magic is not None:
                token_data["magic_link"] = portal_magic
            
        new_token = jwt.encode(token_data, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
        
        response.set_cookie(
            key="__session",
            value=new_token,
            httponly=True,
            max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            samesite="lax",
            secure=True
        )
        return response

    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Erro no ping: {e}")
        return {"status": "skip", "reason": "db_error"}

@router.post("/usuarios", response_class=HTMLResponse)
async def create_usuario(
    request: Request,
    nome: str = Form(...),
    email: str = Form(...),
    nivel: str = Form("USER"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    existente = db.query(models.Usuario).filter(models.Usuario.email == email).first()
    if existente:
        usuarios = db.query(models.Usuario).order_by(models.Usuario.nome).all()
        return templates.TemplateResponse(request, "partials/usuarios_table.html", {
            "usuarios": usuarios,
            "erro": f"E-mail {email} já cadastrado"
        })

    novo_usuario = models.Usuario(
        tenant_id=current_user.tenant_id,
        nome=nome,
        email=email,
        nivel=nivel,
        ativo=True
    )
    db.add(novo_usuario)
    db.commit()

    usuarios = db.query(models.Usuario).order_by(models.Usuario.nome).all()
    return templates.TemplateResponse(request, "partials/usuarios_table.html", {"usuarios": usuarios})

@router.put("/usuarios/{usuario_id}", response_class=HTMLResponse)
async def update_usuario(
    request: Request,
    usuario_id: UUID,
    nome: str = Form(...),
    email: str = Form(...),
    nivel: str = Form("USER"),
    ativo: str = Form("True"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    obj = db.query(models.Usuario).filter(models.Usuario.id == usuario_id).first()
    if not obj:
        return HTMLResponse("<p class='text-red-500'>Usuário não encontrado.</p>", status_code=404)

    obj.nome = nome
    obj.email = email
    obj.nivel = nivel
    obj.ativo = ativo.lower() == "true"
    db.commit()

    usuarios = db.query(models.Usuario).order_by(models.Usuario.nome).all()
    return templates.TemplateResponse(request, "partials/usuarios_table.html", {"usuarios": usuarios})

@router.get("/usuarios/{usuario_id}/impersonar")
async def impersonate_user(
    request: Request,
    usuario_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    from fastapi.responses import RedirectResponse
    from app.core.config import settings
    from jose import jwt
    from datetime import timedelta
    
    target_user = db.query(models.Usuario).filter(models.Usuario.id == usuario_id).first()
    if not target_user:
        return RedirectResponse(url="/usuarios", status_code=303)
        
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    expire = agora_br() + access_token_expires
    
    # Store the admin's original token in __admin_session
    original_token = request.cookies.get("__session")
    
    # Create the new token for the target user, adding an impersonating claim
    token_data = {"exp": expire, "sub": str(target_user.id), "is_impersonating": True}
    if original_token:
        token_data["real_admin_id"] = str(current_user.id)

    imp_token = jwt.encode(token_data, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    
    response = RedirectResponse(url="/tarefas", status_code=303)
    response.set_cookie(
        key="__session",
        value=imp_token,
        httponly=True,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        samesite="lax",
        secure=True
    )
    if original_token:
        response.set_cookie(
            key="__admin_session",
            value=original_token,
            httponly=True,
            max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            samesite="lax",
            secure=True
        )
    return response

@router.get("/usuarios/stop-impersonar")
async def stop_impersonate(request: Request, db: Session = Depends(get_db)):
    from fastapi.responses import RedirectResponse
    from app.core.config import settings
    from jose import jwt
    from datetime import timedelta

    current_token = request.cookies.get("__session")
    if not current_token:
        return RedirectResponse(url="/logout", status_code=303)
        
    try:
        payload = jwt.decode(current_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        real_admin_id = payload.get("real_admin_id")
        
        if not real_admin_id:
            return RedirectResponse(url="/logout", status_code=303)
            
        admin_user = db.query(models.Usuario).filter(models.Usuario.id == real_admin_id).first()
        if not admin_user or not admin_user.ativo:
            return RedirectResponse(url="/logout", status_code=303)
            
        # Gera novo token de admin
        access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        expire = agora_br() + access_token_expires
        
        token_data = {"exp": expire, "sub": str(admin_user.id)}
        
        cliente = payload.get("cliente")
        tenant_id = payload.get("tenant_id")
        portal_cliente_id = payload.get("cliente_id")
        portal_email = payload.get("email_usuario")
        portal_magic = payload.get("magic_link")
        if cliente and tenant_id:
            token_data["cliente"] = cliente
            token_data["tenant_id"] = tenant_id
            if portal_cliente_id:
                token_data["cliente_id"] = portal_cliente_id
            if portal_email:
                token_data["email_usuario"] = portal_email
            if portal_magic is not None:
                token_data["magic_link"] = portal_magic
            
        new_token = jwt.encode(token_data, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
        
        response = RedirectResponse(url="/usuarios", status_code=303)
        response.set_cookie(
            key="__session",
            value=new_token,
            httponly=True,
            max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            samesite="lax",
            secure=True
        )
        # Limpa o cookie antigo se existir por precaução
        response.delete_cookie(key="__admin_session", path="/")
        return response

    except Exception:
        return RedirectResponse(url="/logout", status_code=303)
