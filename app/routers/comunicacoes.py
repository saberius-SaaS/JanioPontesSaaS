"""
Router Web para a Central de Comunicação Interna e Alinhamentos.
Renderiza as páginas HTML principais (lista e detalhes da thread).
Os endpoints de ação e API REST estão modularizados em app.routers.comunicacoes_actions.
"""
from typing import Optional, List
from uuid import UUID
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, and_, desc

from app.core.timezone import agora_br, formatar_brasilia
from app import models
from app.database import get_db
from app.api.deps import require_login
from app.services.comunicacao_service import (
    marcar_como_lido,
    contar_pendencias_usuario,
    usuario_tem_acesso_comunicacao
)
from app.models.comunicacao_interna import (
    PrioridadeComunicacao,
    StatusComunicacao,
    PapelParticipante,
    ComunicacaoInterna,
    ComunicacaoParticipante,
    ComunicacaoMensagem
)

logger = logging.getLogger(__name__)

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia

DEPARTAMENTOS_PADRAO = ["PESSOAL", "FISCAL", "CONTABIL", "SOCIETARIO", "DIRETORIA", "GERAL"]


@router.get("/comunicacoes", response_class=HTMLResponse)
async def listar_comunicacoes_page(
    request: Request,
    filtro: Optional[str] = Query("todas"),  # "todas", "pendentes", "minhas", "copia"
    status_filter: Optional[str] = Query(None),
    departamento_filter: Optional[str] = Query(None),
    cliente_id: Optional[str] = Query(None),
    busca: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Página principal com lista de tópicos e filtros ágeis."""
    tenant_id = current_user.tenant_id
    eh_admin = current_user.nivel in ["ADMIN", "MASTER"]

    query = (
        db.query(ComunicacaoInterna)
        .options(
            joinedload(ComunicacaoInterna.cliente),
            joinedload(ComunicacaoInterna.criado_por),
            joinedload(ComunicacaoInterna.participantes).joinedload(ComunicacaoParticipante.usuario),
            joinedload(ComunicacaoInterna.mensagens)
        )
        .filter(ComunicacaoInterna.tenant_id == tenant_id)
    )

    # 1. Filtro de Segurança / RBAC
    if not eh_admin:
        # Usuário comum só vê onde é criador OU participante
        subq_parts = (
            db.query(ComunicacaoParticipante.comunicacao_id)
            .filter(
                ComunicacaoParticipante.tenant_id == tenant_id,
                ComunicacaoParticipante.usuario_id == current_user.id
            )
            .subquery()
        )
        query = query.filter(
            or_(
                ComunicacaoInterna.criado_por_id == current_user.id,
                ComunicacaoInterna.id.in_(subq_parts)
            )
        )

    # 2. Filtros de Navegação Rápida
    if filtro == "pendentes":
        # Pendente de leitura ou ciência para o usuário logado
        subq_pendentes = (
            db.query(ComunicacaoParticipante.comunicacao_id)
            .filter(
                ComunicacaoParticipante.tenant_id == tenant_id,
                ComunicacaoParticipante.usuario_id == current_user.id,
                or_(
                    ComunicacaoParticipante.lido == False,
                    ComunicacaoParticipante.ciente == False
                )
            )
            .subquery()
        )
        query = query.filter(
            ComunicacaoInterna.status == StatusComunicacao.ABERTO,
            ComunicacaoInterna.id.in_(subq_pendentes)
        )
    elif filtro == "minhas":
        # Criadas por mim
        query = query.filter(ComunicacaoInterna.criado_por_id == current_user.id)
    elif filtro == "copia":
        # Onde estou em cópia de ciência
        subq_copias = (
            db.query(ComunicacaoParticipante.comunicacao_id)
            .filter(
                ComunicacaoParticipante.tenant_id == tenant_id,
                ComunicacaoParticipante.usuario_id == current_user.id,
                ComunicacaoParticipante.papel == PapelParticipante.COPIA_CIENCIA
            )
            .subquery()
        )
        query = query.filter(ComunicacaoInterna.id.in_(subq_copias))

    # 3. Filtros Específicos
    if status_filter:
        query = query.filter(ComunicacaoInterna.status == status_filter)
    if departamento_filter:
        query = query.filter(ComunicacaoInterna.departamento_origem == departamento_filter)
    if cliente_id:
        try:
            c_uuid = UUID(cliente_id)
            query = query.filter(ComunicacaoInterna.cliente_id == c_uuid)
        except ValueError:
            pass

    if busca:
        termo = f"%{busca.strip()}%"
        query = query.filter(
            or_(
                ComunicacaoInterna.codigo.ilike(termo),
                ComunicacaoInterna.titulo.ilike(termo)
            )
        )

    todas_comunicacoes = query.order_by(desc(ComunicacaoInterna.atualizado_em)).all()

    # Prepara lista de clientes e usuários ativos para o modal de criação
    clientes = (
        db.query(models.Cliente)
        .filter(models.Cliente.tenant_id == tenant_id)
        .order_by(models.Cliente.cliente)
        .all()
    )
    usuarios = (
        db.query(models.Usuario)
        .filter(models.Usuario.tenant_id == tenant_id, models.Usuario.ativo == True)
        .order_by(models.Usuario.nome)
        .all()
    )

    # Contagem de pendências do usuário para o badge / alerta
    pendencias_count = contar_pendencias_usuario(db, tenant_id, current_user.id)

    return templates.TemplateResponse(
        request=request,
        name="comunicacoes/index.html",
        context={
            "user": current_user,
            "comunicacoes": todas_comunicacoes,
            "clientes": clientes,
            "usuarios": usuarios,
            "departamentos": DEPARTAMENTOS_PADRAO,
            "filtro": filtro or "todas",
            "status_filter": status_filter or "",
            "departamento_filter": departamento_filter or "",
            "cliente_id": cliente_id or "",
            "busca": busca or "",
            "pendencias_count": pendencias_count,
            "agora_br": agora_br
        }
    )


@router.get("/comunicacoes/{comunicacao_id}", response_class=HTMLResponse)
async def detalhe_comunicacao_page(
    request: Request,
    comunicacao_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Página detalhada da thread de comunicação."""
    tenant_id = current_user.tenant_id

    comunicacao = (
        db.query(ComunicacaoInterna)
        .options(
            joinedload(ComunicacaoInterna.cliente),
            joinedload(ComunicacaoInterna.criado_por),
            joinedload(ComunicacaoInterna.participantes).joinedload(ComunicacaoParticipante.usuario),
            joinedload(ComunicacaoInterna.mensagens).joinedload(ComunicacaoMensagem.usuario)
        )
        .filter(ComunicacaoInterna.id == comunicacao_id, ComunicacaoInterna.tenant_id == tenant_id)
        .first()
    )

    if not comunicacao:
        raise HTTPException(status_code=404, detail="Comunicação não encontrada.")

    # Validar autorização
    if not usuario_tem_acesso_comunicacao(comunicacao, current_user):
        raise HTTPException(status_code=403, detail="Você não tem permissão para acessar esta comunicação.")

    # Registrar leitura automaticamente para o usuário atual
    marcar_como_lido(db, tenant_id, comunicacao.id, current_user.id)

    # Identificar status do participante logado
    meu_registro = next((p for p in comunicacao.participantes if p.usuario_id == current_user.id), None)
    
    # Pode concluir/reabrir: criador ou ADMIN/MASTER
    pode_gerenciar = (current_user.nivel in ["ADMIN", "MASTER"]) or (comunicacao.criado_por_id == current_user.id)

    # Usuários disponíveis para adicionar novos participantes
    usuarios_existentes_ids = {p.usuario_id for p in comunicacao.participantes}
    usuarios_disponiveis = (
        db.query(models.Usuario)
        .filter(
            models.Usuario.tenant_id == tenant_id,
            models.Usuario.ativo == True,
            ~models.Usuario.id.in_(usuarios_existentes_ids)
        )
        .order_by(models.Usuario.nome)
        .all()
    )

    return templates.TemplateResponse(
        request=request,
        name="comunicacoes/detalhe.html",
        context={
            "user": current_user,
            "comunicacao": comunicacao,
            "meu_registro": meu_registro,
            "pode_gerenciar": pode_gerenciar,
            "usuarios_disponiveis": usuarios_disponiveis,
            "agora_br": agora_br
        }
    )


# --- PADRÃO FACADE & CONEXÃO DE SUB-ROTEADORES ---
from app.routers.comunicacoes_actions import (
    router as actions_router,
    criar_comunicacao_endpoint,
    responder_comunicacao_endpoint,
    registrar_ciencia_endpoint,
    alterar_status_endpoint,
    adicionar_participante_endpoint,
    remover_participante_endpoint,
    obter_pendencias_count_endpoint,
)

# Conecta todos os endpoints de ação e API ao router exportado
router.include_router(actions_router)
