"""
Pacote Modular de Serviços Chatwoot e Meta Cloud API
Central de Atendimento - Janio Pontes Contabilidade
"""
from .helpers import (
    _normalize_phone,
    _phones_match,
    _get_phone_search_variants,
    extract_conversations_payload,
    extract_phone_from_contact_info,
    extract_phone_from_conversation
)
from .client import ChatwootClientBase
from .contacts import ChatwootContactsMixin
from .conversations import ChatwootConversationsMixin
from .messages import ChatwootMessagesMixin
from .webhooks import ChatwootWebhooksMixin
from .reports import ChatwootReportsMixin


class ChatwootService(
    ChatwootContactsMixin,
    ChatwootConversationsMixin,
    ChatwootMessagesMixin,
    ChatwootWebhooksMixin,
    ChatwootReportsMixin,
    ChatwootClientBase
):
    """
    Serviço Central e Unificado de Integração com o Chatwoot e Meta Cloud API.
    Composto modularmente por mixins especializados de alta coesão e baixo acoplamento.
    """
    pass


chatwoot_service = ChatwootService()

__all__ = [
    "ChatwootService",
    "chatwoot_service",
    "ChatwootClientBase",
    "_normalize_phone",
    "_phones_match",
    "_get_phone_search_variants",
    "extract_conversations_payload",
    "extract_phone_from_contact_info",
    "extract_phone_from_conversation"
]
