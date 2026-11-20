import logging
from .inspector import DiagnosticInspectorMixin
from .recovery import DiagnosticRecoveryMixin

logger = logging.getLogger(__name__)


class ConversationDiagnosticService(DiagnosticInspectorMixin, DiagnosticRecoveryMixin):
    """
    Serviço de Diagnóstico Técnico e Recuperação Ativa de Conversas.
    Permite auditar a integridade da conversa entre a Conta Setorial e a Conta 1 (Principal),
    detectar mensagens de clientes retidas e executar sincronização corretiva imediata.
    """
    pass


diagnostic_service = ConversationDiagnosticService()
