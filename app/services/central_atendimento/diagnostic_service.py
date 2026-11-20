"""
Facade para o módulo modularizado de diagnóstico e recuperação de conversas da Central de Atendimento.
Mantém 100% de compatibilidade retroativa com todos os importadores existentes.
"""
from .diagnostic import (
    ConversationDiagnosticService,
    diagnostic_service,
    _format_timestamp_br,
    _obter_area_e_inbox_por_account,
)

__all__ = [
    "ConversationDiagnosticService",
    "diagnostic_service",
    "_format_timestamp_br",
    "_obter_area_e_inbox_por_account",
]
