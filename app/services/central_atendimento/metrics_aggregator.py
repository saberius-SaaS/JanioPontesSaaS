"""
Facade para o pacote modular app.services.central_atendimento.metrics.
Preserva 100% de compatibilidade retroativa para todos os chamadores e testes.
"""
from .metrics import (
    SLA_CRITICO_SEGUNDOS,
    SLA_ALERTA_SEGUNDOS,
    BRT,
    _obter_timestamps_periodo,
    _formatar_tempo_segundos,
    _extrair_dados_summary,
    _calcular_frt_conversa,
    _analisar_sla_conversa,
    calcular_resumo_operacional,
    calcular_metricas_atendentes,
)

__all__ = [
    "SLA_CRITICO_SEGUNDOS",
    "SLA_ALERTA_SEGUNDOS",
    "BRT",
    "_obter_timestamps_periodo",
    "_formatar_tempo_segundos",
    "_extrair_dados_summary",
    "_calcular_frt_conversa",
    "_analisar_sla_conversa",
    "calcular_resumo_operacional",
    "calcular_metricas_atendentes",
]
