from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
from typing import Optional, Any
import logging

from app.database import get_db
from app.core.config import settings
from app.core.chatwoot_service import (
    chatwoot_service,
    extract_phone_from_conversation,
    extract_phone_from_contact_info
)
from app.services.central_atendimento.lifecycle import lifecycle_service
from app.services.central_atendimento.diagnostic_service import diagnostic_service
from app.services.central_atendimento.conversation_service import (
    conversation_service,
    MENSAGEM_PADRAO_ENCERRAMENTO,
    _CONVERSAS_CACHE,
    _CACHE_TTL,
    _LAST_KNOWN_ACCOUNT_CONVS,
    invalidar_cache_telefones_central,
    obter_mapa_telefones_saas as _obter_mapa_telefones_saas,
    resolver_info_por_telefone as _resolver_info_por_telefone,
    resolver_nome_por_telefone as _resolver_nome_por_telefone
)
from app.services.central_atendimento.helpers import (
    _obter_usuario_atual,
    _obter_contas_permitidas_usuario,
    _validar_permissao_conta,
    MAPA_NOMES_AREAS,
    _calcular_can_reply_conversa,
    _is_incoming_message,
    _is_outgoing_message,
    _is_template_message,
    formatar_mensagem_com_atendente,
    remover_cabecalho_atendente
)
from .schemas import StatusRequest, TransferirRequest, AtribuirAgenteRequest

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/conversas")
async def listar_conversas(
    request: Request,
    area: Optional[str] = "ALL",
    status_filter: Optional[str] = "open",
    query: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Lista conversas filtradas respeitando as permissões do departamento do usuário logado.
    """
    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    return await conversation_service.listar_conversas(
        db=db,
        user=user,
        area=area,
        status_filter=status_filter,
        query=query
    )


@router.get("/agentes/{account_id}")
async def listar_agentes_da_conta(account_id: int, request: Request, db: Session = Depends(get_db)):
    """
    Retorna a lista de agentes cadastrados na conta especificada do Chatwoot após validar permissão de área.
    """
    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    await run_in_threadpool(_validar_permissao_conta, user, account_id, db)
    db.close()

    agents = await conversation_service.listar_agentes_da_conta(account_id)
    return {"status": "success", "agents": agents}


@router.post("/conversas/{account_id}/{conversation_id}/atribuir-agente")
async def atribuir_agente_conversa(
    account_id: int,
    conversation_id: int,
    payload: AtribuirAgenteRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Atribui ou reatribui a conversa a um agente do mesmo setor (ou desatribui se agent_id for None/0).
    """
    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    await run_in_threadpool(_validar_permissao_conta, user, account_id, db)
    db.close()

    sucesso = await conversation_service.atribuir_agente(account_id, conversation_id, payload.agent_id)
    if sucesso:
        return {"status": "success", "agent_id": payload.agent_id}
    raise HTTPException(status_code=500, detail="Falha ao reatribuir agente no Chatwoot")


@router.post("/conversas/{account_id}/{conversation_id}/status")
async def alterar_status_conversa(
    account_id: int,
    conversation_id: int,
    payload: StatusRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Altera o status da conversa (open, resolved, pending) com sincronização do ciclo de vida.
    Ao encerrar manualmente (status='resolved'), envia automaticamente a mensagem padrão de despedida.
    """
    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    await run_in_threadpool(_validar_permissao_conta, user, account_id, db)
    db.close()

    sucesso = await conversation_service.alterar_status(
        account_id=account_id,
        conversation_id=conversation_id,
        status=payload.status,
        enviar_mensagem_encerramento=payload.enviar_mensagem_encerramento,
        user=user
    )
    if sucesso:
        return {"status": "success", "new_status": payload.status}
    raise HTTPException(status_code=500, detail="Falha ao alterar status da conversa no Chatwoot")


@router.post("/conversas/{account_id}/{conversation_id}/transferir")
async def transferir_conversa(
    account_id: int,
    conversation_id: int,
    payload: TransferirRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Transfere a conversa para outro setor (DIRETORIA, SOCIETARIO, PESSOAL, FISCAL, CONTABIL).
    """
    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    await run_in_threadpool(_validar_permissao_conta, user, account_id, db)
    db.close()

    target_area = payload.target_area.upper().strip()
    if target_area not in settings.CHATWOOT_AREA_ACCOUNTS:
        raise HTTPException(status_code=400, detail=f"Área '{target_area}' é inválida.")

    sucesso = await conversation_service.transferir_conversa(account_id, conversation_id, target_area)
    if sucesso:
        return {"status": "success", "target_area": target_area}
    raise HTTPException(status_code=500, detail="Falha ao processar transferência")


@router.post("/conversas/limpar-expiradas")
async def limpar_conversas_expiradas_on_demand(request: Request, db: Session = Depends(get_db)):
    """
    Executa sob demanda a varredura e encerramento automático de conversas com inatividade superior a 24 horas.
    """
    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    db.close()

    resultado = await lifecycle_service.executar_limpeza_conversas_expiradas(max_idle_hours=24)
    return {
        "status": "success",
        "message": f"Limpeza concluída: {resultado.get('total_encerradas', 0)} conversas inativas (+24h) foram encerradas.",
        "total_encerradas": resultado.get("total_encerradas", 0),
        "detalhes": resultado.get("detalhes_por_conta", {})
    }


@router.get("/conversas/{account_id}/{conversation_id}/diagnostico")
async def obter_diagnostico_conversa(
    account_id: int,
    conversation_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Retorna auditoria e diagnóstico técnico em tempo real da conversa.
    """
    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    db.close()
    return await diagnostic_service.diagnosticar_conversa(account_id, conversation_id, user)


@router.post("/conversas/{account_id}/{conversation_id}/recuperar")
async def recuperar_sincronizacao_conversa(
    account_id: int,
    conversation_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Executa ação corretiva imediata na conversa.
    """
    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    db.close()
    resultado = await diagnostic_service.recuperar_conversa(account_id, conversation_id, user)
    _CONVERSAS_CACHE.clear()
    return resultado


@router.get("/conversas/{account_id}/{conversation_id}/sync-status")
async def obter_status_sincronizacao_conversa(
    account_id: int,
    conversation_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Retorna se existem mensagens pendentes da Conta 1 retidas para esta conversa.
    """
    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    await run_in_threadpool(_validar_permissao_conta, user, account_id, db)
    db.close()
    return await diagnostic_service.verificar_status_sincronizacao(account_id, conversation_id)


@router.post("/conversas/{account_id}/{conversation_id}/sincronizar")
async def sincronizar_conversa_atendimento(
    account_id: int,
    conversation_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Executa a sincronização contextual de mensagens retidas na Conta 1 direto pelo chat.
    """
    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    await run_in_threadpool(_validar_permissao_conta, user, account_id, db)
    db.close()

    resultado = await diagnostic_service.sincronizar_mensagens_retidas(account_id, conversation_id, user)
    _CONVERSAS_CACHE.clear()
    return resultado


@router.post("/conversas/{account_id}/{conversation_id}/sanitizar")
async def sanitizar_conversa_atendimento(
    account_id: int,
    conversation_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Executa a sanitização e normalização completa da conversa:
    - Trava anti-bot na Conta Principal
    - Reset da máquina de estados da IA e cache departamental
    - Normalização de etiquetas e garantia de status 'open'
    - Injeção de nota interna de auditoria
    """
    from app.services.central_atendimento.sanitizer import conversation_sanitizer, is_admin_user

    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    await run_in_threadpool(_validar_permissao_conta, user, account_id, db)
    if not is_admin_user(user):
        db.close()
        raise HTTPException(
            status_code=403,
            detail="Apenas administradores têm permissão para sanitizar conversas."
        )
    db.close()

    admin_nome = getattr(user, "nome", None) or getattr(user, "name", "Administrador")
    resultado = await conversation_sanitizer.sanitizar(
        account_id=account_id,
        conversation_id=conversation_id,
        admin_nome=admin_nome
    )
    _CONVERSAS_CACHE.clear()
    return resultado


@router.post("/conversas/sanitizar-telefone")
async def sanitizar_conversa_por_telefone(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Sanitiza conversas associadas a um número de telefone específico (Admin-only).
    Útil quando a conversa sequer chegou/apareceu no painel do SaaS.
    """
    from app.services.central_atendimento.sanitizer import conversation_sanitizer, is_admin_user

    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    if not is_admin_user(user):
        db.close()
        raise HTTPException(
            status_code=403,
            detail="Apenas administradores têm permissão para sanitizar conversas por telefone."
        )
    db.close()

    try:
        data = await request.json()
    except Exception:
        data = {}

    telefone = data.get("telefone") or data.get("phone")
    if not telefone:
        raise HTTPException(status_code=400, detail="Número de telefone é obrigatório.")

    area = data.get("area")
    admin_nome = getattr(user, "nome", None) or getattr(user, "name", "Administrador")

    resultado = await conversation_sanitizer.sanitizar_por_telefone(
        phone_number=telefone,
        admin_nome=admin_nome,
        target_area=area
    )
    _CONVERSAS_CACHE.clear()
    return resultado


__all__ = [
    "router",
    "listar_conversas",
    "listar_agentes_da_conta",
    "atribuir_agente_conversa",
    "alterar_status_conversa",
    "transferir_conversa",
    "limpar_conversas_expiradas_on_demand",
    "obter_diagnostico_conversa",
    "recuperar_sincronizacao_conversa",
    "obter_status_sincronizacao_conversa",
    "sincronizar_conversa_atendimento",
    "sanitizar_conversa_atendimento",
    "sanitizar_conversa_por_telefone",
    "MENSAGEM_PADRAO_ENCERRAMENTO",
    "_CONVERSAS_CACHE",
    "_CACHE_TTL",
    "_LAST_KNOWN_ACCOUNT_CONVS",
    "invalidar_cache_telefones_central",
    "_obter_mapa_telefones_saas",
    "_resolver_info_por_telefone",
    "_resolver_nome_por_telefone",
    "_obter_usuario_atual",
    "_validar_permissao_conta",
    "_obter_contas_permitidas_usuario",
    "MAPA_NOMES_AREAS",
    "_calcular_can_reply_conversa",
    "_is_incoming_message",
    "_is_outgoing_message",
    "_is_template_message",
    "formatar_mensagem_com_atendente",
    "remover_cabecalho_atendente",
    "conversation_service",
    "chatwoot_service",
    "extract_phone_from_conversation",
    "extract_phone_from_contact_info"
]
