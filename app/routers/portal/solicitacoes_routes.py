from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from sqlalchemy import text

from app import models
from app.database import get_db
from app.api.deps import require_cliente_login
from app.core.timezone import agora_br
from app.core.storage_service import storage_service
from ._shared import templates, is_cliente_mei

router = APIRouter()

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
        "solicitacoes": solicitacoes,
        "is_mei": is_cliente_mei(db, cliente_id)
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
        "sucesso": False,
        "is_mei": is_cliente_mei(db, cliente_id)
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
    Form submission simples com upload opcional e histórico no pedido.
    """
    form = await request.form()
    mensagem = form.get("mensagem")
    arquivo = form.get("arquivo")
    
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
    
    return templates.TemplateResponse(request, "portal/solicitacao_view.html", {
        "request": request,
        "cliente": cliente_nome,
        "solicitacao": solic,
        "sucesso": True,
        "is_mei": is_cliente_mei(db, cliente_id)
    })
