"""
Router API / HTML para a funcionalidade de Processos Internos.
"""
from typing import Optional
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Form, Query, status
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, desc

from app.core.timezone import agora_br
from app import models
from app.database import get_db
from app.api.deps import require_login
from app.schemas.processo_interno import ProcessoInternoCreate, ProcessoAtuacaoCreate
from app.services.processo_interno_service import criar_processo_interno, registrar_atuacao, editar_processo_interno, usuario_tem_acesso_processo
from app.models.processo_interno import StatusProcesso, PrioridadeProcesso, VisibilidadeProcesso

from app.core.timezone import agora_br, formatar_brasilia

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia


@router.get("/processos-internos", response_class=HTMLResponse)
async def listar_processos_page(
    request: Request,
    status_filter: Optional[str] = Query(None),
    area_filter: Optional[str] = Query(None),
    prioridade_filter: Optional[str] = Query(None),
    visibilidade_filter: Optional[str] = Query(None),
    busca: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Página principal de listagem dos Processos Internos com filtro de visibilidade."""
    query = (
        db.query(models.ProcessoInterno)
        .options(
            joinedload(models.ProcessoInterno.cliente),
            joinedload(models.ProcessoInterno.responsavel_atual),
            joinedload(models.ProcessoInterno.criado_por),
            joinedload(models.ProcessoInterno.atuacoes)
        )
        .filter(models.ProcessoInterno.tenant_id == current_user.tenant_id)
    )

    if status_filter:
        query = query.filter(models.ProcessoInterno.status == status_filter)
    if area_filter:
        query = query.filter(models.ProcessoInterno.area_atual == area_filter)
    if prioridade_filter:
        query = query.filter(models.ProcessoInterno.prioridade == prioridade_filter)
    if visibilidade_filter:
        query = query.filter(models.ProcessoInterno.visibilidade == visibilidade_filter)
    if busca:
        termo = f"%{busca}%"
        query = query.filter(
            or_(
                models.ProcessoInterno.codigo.ilike(termo),
                models.ProcessoInterno.titulo.ilike(termo),
                models.ProcessoInterno.descricao.ilike(termo)
            )
        )

    todos_processos = query.order_by(desc(models.ProcessoInterno.criado_em)).all()
    
    # Filtra processos visíveis para o usuário atual (ABERTO ou RESTRITO permitido)
    processos = [p for p in todos_processos if usuario_tem_acesso_processo(p, current_user)]

    clientes = db.query(models.Cliente).filter(models.Cliente.tenant_id == current_user.tenant_id).order_by(models.Cliente.cliente).all()
    usuarios = db.query(models.Usuario).filter(models.Usuario.tenant_id == current_user.tenant_id, models.Usuario.ativo == True).order_by(models.Usuario.nome).all()

    return templates.TemplateResponse(
        request=request,
        name="processos_internos/index.html",
        context={
            "user": current_user,
            "processos": processos,
            "clientes": clientes,
            "usuarios": usuarios,
            "status_filter": status_filter or "",
            "area_filter": area_filter or "",
            "prioridade_filter": prioridade_filter or "",
            "visibilidade_filter": visibilidade_filter or "",
            "busca": busca or "",
            "agora_br": agora_br
        }
    )


@router.post("/processos-internos", response_class=JSONResponse)
async def criar_processo_endpoint(
    request: Request,
    titulo: str = Form(...),
    descricao: str = Form(...),
    area_atual: str = Form(...),
    prioridade: str = Form("MEDIA"),
    visibilidade: str = Form("ABERTO"),
    cliente_id: Optional[str] = Form(None),
    responsavel_atual_id: Optional[str] = Form(None),
    data_limite: Optional[str] = Form(None),
    prazo_etapa: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Endpoint para criar um novo processo interno."""
    cliente_uuid = UUID(cliente_id) if cliente_id else None
    responsavel_uuid = UUID(responsavel_atual_id) if responsavel_atual_id else None
    dt_limite = datetime.fromisoformat(data_limite) if data_limite else None
    dt_etapa = datetime.fromisoformat(prazo_etapa) if prazo_etapa else None

    dados = ProcessoInternoCreate(
        titulo=titulo,
        descricao=descricao,
        cliente_id=cliente_uuid,
        area_atual=area_atual,
        responsavel_atual_id=responsavel_uuid,
        prioridade=PrioridadeProcesso(prioridade),
        visibilidade=VisibilidadeProcesso(visibilidade),
        data_limite=dt_limite,
        prazo_etapa=dt_etapa
    )

    processo = criar_processo_interno(db, current_user.tenant_id, current_user, dados)
    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content={"success": True, "message": "Processo Interno criado com sucesso!", "codigo": processo.codigo, "id": str(processo.id)}
    )


@router.get("/processos-internos/{processo_id}", response_class=HTMLResponse)
async def detalhe_processo_page(
    request: Request,
    processo_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Página de detalhes com validação de visibilidade restrita."""
    processo = (
        db.query(models.ProcessoInterno)
        .options(
            joinedload(models.ProcessoInterno.cliente),
            joinedload(models.ProcessoInterno.responsavel_atual),
            joinedload(models.ProcessoInterno.criado_por),
            joinedload(models.ProcessoInterno.atuacoes).joinedload(models.ProcessoAtuacao.usuario),
            joinedload(models.ProcessoInterno.atuacoes).joinedload(models.ProcessoAtuacao.responsavel_anterior),
            joinedload(models.ProcessoInterno.atuacoes).joinedload(models.ProcessoAtuacao.responsavel_destino)
        )
        .filter(models.ProcessoInterno.id == processo_id, models.ProcessoInterno.tenant_id == current_user.tenant_id)
        .first()
    )

    if not processo:
        raise HTTPException(status_code=404, detail="Processo não encontrado")

    # Validação de acesso a processo RESTRITO
    if not usuario_tem_acesso_processo(processo, current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Este processo é RESTRITO e você não possui permissão para acessá-lo."
        )

    usuarios = db.query(models.Usuario).filter(models.Usuario.tenant_id == current_user.tenant_id, models.Usuario.ativo == True).order_by(models.Usuario.nome).all()

    # Verifica se o usuário atual pode finalizar (criador, responsável atual ou admin/master)
    pode_finalizar = (
        (processo.criado_por_id == current_user.id)
        or (processo.responsavel_atual_id == current_user.id)
        or (current_user.nivel in ["ADMIN", "MASTER"])
    )

    return templates.TemplateResponse(
        request=request,
        name="processos_internos/detalhe.html",
        context={
            "user": current_user,
            "processo": processo,
            "usuarios": usuarios,
            "pode_finalizar": pode_finalizar,
            "agora_br": agora_br
        }
    )


@router.post("/processos-internos/{processo_id}/atuar", response_class=JSONResponse)
async def atuar_processo_endpoint(
    request: Request,
    processo_id: UUID,
    descricao: str = Form(...),
    status_novo: str = Form(...),
    area_destino: Optional[str] = Form(None),
    responsavel_destino_id: Optional[str] = Form(None),
    prazo_etapa: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Endpoint para registrar uma nova atuação/trâmite no processo."""
    resp_uuid = UUID(responsavel_destino_id) if responsavel_destino_id else None
    dt_etapa = datetime.fromisoformat(prazo_etapa) if prazo_etapa else None

    dados = ProcessoAtuacaoCreate(
        descricao=descricao,
        area_destino=area_destino,
        responsavel_destino_id=resp_uuid,
        status_novo=StatusProcesso(status_novo),
        prazo_etapa=dt_etapa
    )

    registrar_atuacao(db, current_user.tenant_id, current_user, processo_id, dados)
    return JSONResponse(
        content={"success": True, "message": "Atuação registrada com sucesso!"}
    )


@router.post("/processos-internos/{processo_id}/editar", response_class=JSONResponse)
async def editar_processo_endpoint(
    request: Request,
    processo_id: UUID,
    titulo: str = Form(...),
    descricao: str = Form(...),
    area_atual: str = Form(...),
    prioridade: str = Form("MEDIA"),
    visibilidade: str = Form("ABERTO"),
    cliente_id: Optional[str] = Form(None),
    responsavel_atual_id: Optional[str] = Form(None),
    data_limite: Optional[str] = Form(None),
    prazo_etapa: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Endpoint para editar os dados gerais de um processo interno existente."""
    cliente_uuid = UUID(cliente_id) if cliente_id else None
    responsavel_uuid = UUID(responsavel_atual_id) if responsavel_atual_id else None
    dt_limite = datetime.fromisoformat(data_limite) if data_limite else None
    dt_etapa = datetime.fromisoformat(prazo_etapa) if prazo_etapa else None

    editar_processo_interno(
        db=db,
        tenant_id=current_user.tenant_id,
        usuario_atual=current_user,
        processo_id=processo_id,
        titulo=titulo,
        descricao=descricao,
        cliente_id=cliente_uuid,
        area_atual=area_atual,
        responsavel_atual_id=responsavel_uuid,
        prioridade=PrioridadeProcesso(prioridade),
        visibilidade=VisibilidadeProcesso(visibilidade),
        data_limite=dt_limite,
        prazo_etapa=dt_etapa
    )

    return JSONResponse(
        content={"success": True, "message": "Processo atualizado com sucesso!"}
    )
