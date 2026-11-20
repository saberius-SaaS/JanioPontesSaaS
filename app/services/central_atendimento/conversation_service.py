"""
Facade para o pacote modular app.services.central_atendimento.conversations.
Preserva 100% de compatibilidade retroativa para todos os chamadores e testes.
"""
from .conversations import (
    ConversationService,
    conversation_service,
    MENSAGEM_PADRAO_ENCERRAMENTO,
    _CONVERSAS_CACHE,
    _CACHE_TTL,
    _TELEFONES_MAPA_CACHE,
    _TELEFONES_MAPA_TTL,
    _LAST_KNOWN_ACCOUNT_CONVS,
    invalidar_cache_telefones_central,
    obter_mapa_telefones_saas,
    resolver_info_por_telefone,
    resolver_nome_por_telefone,
    listar_conversas_operacionais,
    listar_agentes_da_conta,
    atribuir_agente,
    alterar_status,
    transferir_conversa
)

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
