"""
Serviço de Integração com o Chatwoot
Central de Atendimento - Janio Pontes Contabilidade

Módulo Fachada (Facade) para retrocompatibilidade total com o pacote modular `app.services.chatwoot`.
Preserva rigorosamente 100% dos símbolos, contratos e instâncias para todas as 41 referências do sistema.
"""
from app.services.chatwoot import (
    ChatwootService,
    chatwoot_service,
    ChatwootClientBase,
    _normalize_phone,
    _phones_match,
    _get_phone_search_variants,
    extract_conversations_payload,
    extract_phone_from_contact_info,
    extract_phone_from_conversation
)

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
