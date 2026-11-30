"""
Pacote Modular de Sanitização e Auto-Cura de Conversas (Sanitizer)
Central de Atendimento - Janio Pontes Contabilidade
"""
from .core import ConversationSanitizer, conversation_sanitizer
from .rules import is_admin_user, is_admin_email, parse_sanitizar_command
from .audit import formatar_relatorio_sanitizacao, injetar_nota_auditoria
from .healing import curar_e_sincronizar_janela

__all__ = [
    "ConversationSanitizer",
    "conversation_sanitizer",
    "is_admin_user",
    "is_admin_email",
    "parse_sanitizar_command",
    "formatar_relatorio_sanitizacao",
    "injetar_nota_auditoria",
    "curar_e_sincronizar_janela"
]
