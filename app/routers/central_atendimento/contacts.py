from fastapi import APIRouter, Depends, HTTPException, Request, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from typing import Optional
import logging
import re
import uuid

from app.database import get_db
from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service
from app.models.cliente import Cliente
from app.models.contato import Contato
from app.services.central_atendimento.outbound_service import outbound_service
from app.services.central_atendimento.broadcast_service import broadcast_service
from app.services.central_atendimento.contact_service import contact_service
from app.services.central_atendimento.helpers import (
    _obter_usuario_atual,
    _obter_contas_permitidas_usuario
)
from .schemas import ContatoSchema, IniciarConversaSchema, DisparoMultiploRequest
from .conversations import invalidar_cache_telefones_central, _CONVERSAS_CACHE

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/contatos")
def listar_contatos(
    request: Request,
    tipo: Optional[str] = None,
    query: Optional[str] = None,
    cliente_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Lista os contatos cadastrados no SaaS com filtros por tipo, busca ou cliente_id.
    """
    user = _obter_usuario_atual(request, db)
    q = db.query(Contato)
    if tipo and tipo != "TODOS":
        q = q.filter(Contato.tipo == tipo)
    if cliente_id:
        q = q.filter(Contato.cliente_id == cliente_id)
    if query:
        term = f"%{query.strip()}%"
        q = q.filter((Contato.nome.ilike(term)) | (Contato.telefone.ilike(term)) | (Contato.email.ilike(term)))

    contatos = q.order_by(Contato.nome.asc()).all()
    clientes = db.query(Cliente).filter(
        or_(Cliente.status.is_(None), func.upper(Cliente.status) != "INATIVO")
    ).all()
    mapa_clientes = {
        str(c.id): (f"{c.cliente} ({c.nome_fantasia})" if c.nome_fantasia and c.nome_fantasia != c.cliente else c.cliente)
        for c in clientes
    }

    res = [
        contact_service.formatar_contato_dict(
            ct,
            mapa_clientes.get(str(ct.cliente_id)) if ct.cliente_id else None
        )
        for ct in contatos
    ]
    return {"status": "success", "contatos": res}


@router.post("/contatos")
def criar_contato(
    payload: ContatoSchema,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Cadastra um novo contato (vinculado a um cliente ou avulso) e sincroniza com o Chatwoot.
    """
    user = _obter_usuario_atual(request, db)
    tenant_id = user.tenant_id if user else None

    digits = re.sub(r'[^0-9]', '', payload.telefone)
    if not digits:
        raise HTTPException(status_code=400, detail="Número de telefone inválido")

    c_id = payload.cliente_id if (payload.cliente_id and payload.cliente_id.strip()) else None
    if c_id:
        try:
            c_id = uuid.UUID(str(c_id))
        except Exception:
            pass

    novo_contato = Contato(
        nome=payload.nome.strip(),
        telefone=payload.telefone.strip(),
        email=payload.email.strip() if payload.email else None,
        cargo_funcao=payload.cargo_funcao.strip() if payload.cargo_funcao else None,
        tipo=payload.tipo if payload.tipo else "CLIENTE_VINCULADO",
        cliente_id=c_id,
        observacoes=payload.observacoes.strip() if payload.observacoes else None,
        tenant_id=tenant_id
    )

    db.add(novo_contato)
    db.commit()
    db.refresh(novo_contato)

    nome_chatwoot = contact_service.gerar_nome_chatwoot(novo_contato.nome, novo_contato.cliente_id, db)

    # Sincronizar em background com todas as contas do Chatwoot
    background_tasks.add_task(
        chatwoot_service.atualizar_contato_em_todas_as_contas,
        phone_number=novo_contato.telefone,
        new_name=nome_chatwoot,
        email=novo_contato.email
    )

    invalidar_cache_telefones_central()
    _CONVERSAS_CACHE.clear()

    return {
        "status": "success",
        "contato": contact_service.formatar_contato_dict(novo_contato)
    }


@router.put("/contatos/{id}")
def atualizar_contato(
    id: str,
    payload: ContatoSchema,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Atualiza dados de um contato existente e sincroniza com o Chatwoot.
    """
    try:
        target_id = uuid.UUID(str(id))
    except Exception:
        target_id = id

    ct = db.query(Contato).filter(Contato.id == target_id).first()
    if not ct:
        raise HTTPException(status_code=404, detail="Contato não encontrado")

    c_id = payload.cliente_id if (payload.cliente_id and payload.cliente_id.strip()) else None
    if c_id:
        try:
            c_id = uuid.UUID(str(c_id))
        except Exception:
            pass

    ct.nome = payload.nome.strip()
    ct.telefone = payload.telefone.strip()
    ct.email = payload.email.strip() if payload.email else None
    ct.cargo_funcao = payload.cargo_funcao.strip() if payload.cargo_funcao else None
    ct.tipo = payload.tipo if payload.tipo else "CLIENTE_VINCULADO"
    ct.cliente_id = c_id
    ct.observacoes = payload.observacoes.strip() if payload.observacoes else None

    db.commit()

    nome_chatwoot = contact_service.gerar_nome_chatwoot(ct.nome, ct.cliente_id, db)

    # Sincronizar em background com todas as contas do Chatwoot
    background_tasks.add_task(
        chatwoot_service.atualizar_contato_em_todas_as_contas,
        phone_number=ct.telefone,
        new_name=nome_chatwoot,
        email=ct.email
    )

    invalidar_cache_telefones_central()
    _CONVERSAS_CACHE.clear()

    return {"status": "success", "message": "Contato atualizado com sucesso"}


@router.delete("/contatos/{id}")
def deletar_contato(
    id: str,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Exclui um contato do sistema.
    """
    try:
        target_id = uuid.UUID(str(id))
    except Exception:
        target_id = id

    ct = db.query(Contato).filter(Contato.id == target_id).first()
    if not ct:
        raise HTTPException(status_code=404, detail="Contato não encontrado")

    db.delete(ct)
    db.commit()
    invalidar_cache_telefones_central()
    _CONVERSAS_CACHE.clear()
    return {"status": "success", "message": "Contato excluído com sucesso"}


@router.get("/clientes-lista")
def listar_clientes_simplificados(request: Request, db: Session = Depends(get_db)):
    """
    Retorna a lista simplificada de todas as empresas clientes ativas para dropdowns de vinculação.
    """
    user = _obter_usuario_atual(request, db)
    lista = contact_service.obter_clientes_simplificados(db=db, user=user)
    return {"status": "success", "clientes_disponiveis": lista}


@router.get("/cliente-info")
async def obter_raio_x_cliente(request: Request, phone: Optional[str] = None, db: Session = Depends(get_db)):
    """
    Busca no banco PostgreSQL a resolução de contato/cliente pelo telefone.
    """
    user = _obter_usuario_atual(request, db)
    return contact_service.obter_raio_x_cliente(db=db, phone=phone, user=user)


@router.post("/contatos/importar-chatwoot")
async def importar_contatos_chatwoot(request: Request, db: Session = Depends(get_db)):
    """
    Importa/Sincroniza todos os contatos existentes do Chatwoot para a base PostgreSQL.
    """
    user = _obter_usuario_atual(request, db)
    return await contact_service.importar_contatos_chatwoot(db=db, user=user)


@router.post("/iniciar-conversa")
async def iniciar_conversa_outbound(data: IniciarConversaSchema, request: Request, db: Session = Depends(get_db)):
    """
    Inicia ativamente uma nova conversa (outbound) no Chatwoot enviando obrigatoriamente um template aprovado.
    """
    user = _obter_usuario_atual(request, db)
    return await outbound_service.iniciar_conversa_outbound(data=data, user=user, db=db)


@router.post("/disparo-multiplo")
async def executar_disparo_multiplo(data: DisparoMultiploRequest, request: Request, db: Session = Depends(get_db)):
    """
    Executa o Disparo Múltiplo de mensagens ativas (Outbound) via Templates Meta WhatsApp para a lista de contatos.
    """
    user = _obter_usuario_atual(request, db)
    return await broadcast_service.executar_disparo_multiplo(data=data, user=user, db=db)


@router.get("/janela-status")
async def consultar_status_janela(
    request: Request,
    telefone: Optional[str] = None,
    contato_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Verifica em tempo real se o contato/telefone possui Janela de 24h Meta ativa
    e qual foi o último departamento/conversa envolvido.
    """
    return await contact_service.consultar_status_janela(
        db=db,
        telefone=telefone,
        contato_id=contato_id
    )


__all__ = [
    "router",
    "listar_contatos",
    "criar_contato",
    "atualizar_contato",
    "deletar_contato",
    "listar_clientes_simplificados",
    "obter_raio_x_cliente",
    "importar_contatos_chatwoot",
    "iniciar_conversa_outbound",
    "executar_disparo_multiplo",
    "consultar_status_janela",
    "_obter_usuario_atual",
    "_obter_contas_permitidas_usuario",
    "invalidar_cache_telefones_central",
    "_CONVERSAS_CACHE",
    "contact_service"
]
