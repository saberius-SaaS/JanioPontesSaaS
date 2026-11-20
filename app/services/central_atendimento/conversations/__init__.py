from typing import Optional, Any
from sqlalchemy.orm import Session

from ._common import (
    MENSAGEM_PADRAO_ENCERRAMENTO,
    _CONVERSAS_CACHE,
    _CACHE_TTL,
    _TELEFONES_MAPA_CACHE,
    _TELEFONES_MAPA_TTL,
    _LAST_KNOWN_ACCOUNT_CONVS,
    invalidar_cache_telefones_central,
    obter_mapa_telefones_saas,
    resolver_info_por_telefone,
    resolver_nome_por_telefone
)
from .fetcher import listar_conversas_operacionais
from .actions import (
    listar_agentes_da_conta,
    atribuir_agente,
    alterar_status,
    transferir_conversa
)


class ConversationService:
    """
    Fachada unificada para o pacote modular app.services.central_atendimento.conversations.
    """

    def obter_mapa_telefones_saas(self, db: Session, tenant_id: Optional[Any] = None) -> dict[str, dict[str, str]]:
        return obter_mapa_telefones_saas(db, tenant_id)

    def resolver_info_por_telefone(self, phone: str, mapa_telefones: dict[str, Any]) -> Optional[dict[str, str]]:
        return resolver_info_por_telefone(phone, mapa_telefones)

    def resolver_nome_por_telefone(self, phone: str, mapa_telefones: dict[str, Any]) -> Optional[str]:
        return resolver_nome_por_telefone(phone, mapa_telefones)

    async def listar_conversas(
        self,
        db: Session,
        user: Any,
        area: Optional[str] = "ALL",
        status_filter: Optional[str] = "open",
        query: Optional[str] = None
    ) -> dict:
        return await listar_conversas_operacionais(db, user, area, status_filter, query)

    async def listar_agentes_da_conta(self, account_id: int) -> list[dict]:
        return await listar_agentes_da_conta(account_id)

    async def atribuir_agente(self, account_id: int, conversation_id: int, agent_id: Optional[int]) -> bool:
        return await atribuir_agente(account_id, conversation_id, agent_id)

    async def alterar_status(
        self,
        account_id: int,
        conversation_id: int,
        status: str,
        enviar_mensagem_encerramento: bool,
        user: Any
    ) -> bool:
        return await alterar_status(account_id, conversation_id, status, enviar_mensagem_encerramento, user)

    async def transferir_conversa(self, account_id: int, conversation_id: int, target_area: str) -> bool:
        return await transferir_conversa(account_id, conversation_id, target_area)


conversation_service = ConversationService()

__all__ = [
    "ConversationService",
    "conversation_service",
    "MENSAGEM_PADRAO_ENCERRAMENTO",
    "_CONVERSAS_CACHE",
    "_CACHE_TTL",
    "_TELEFONES_MAPA_CACHE",
    "_TELEFONES_MAPA_TTL",
    "_LAST_KNOWN_ACCOUNT_CONVS",
    "invalidar_cache_telefones_central",
    "obter_mapa_telefones_saas",
    "resolver_info_por_telefone",
    "resolver_nome_por_telefone",
    "listar_conversas_operacionais",
    "listar_agentes_da_conta",
    "atribuir_agente",
    "alterar_status",
    "transferir_conversa"
]
