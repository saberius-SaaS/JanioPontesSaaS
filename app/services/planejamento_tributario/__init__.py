"""
Módulo de Planejamento Tributário.
Exporta Engine, Tipos e Submodalidades do Lucro Real.
"""
from .types import (
    DadosPlanejamentoInput,
    BalanceteTrimestralInput,
    CenarioTributarioResult,
    SubmodalidadeRealResult,
    RelatorioComparativoResult,
)
from .lucro_real_submodalidades import LucroRealSubmodalidadesEngine
from .engine import PlanejamentoTributarioEngine

# Alias para compatibilidade
PlanejamentoTributarioService = PlanejamentoTributarioEngine

__all__ = [
    "DadosPlanejamentoInput",
    "BalanceteTrimestralInput",
    "CenarioTributarioResult",
    "SubmodalidadeRealResult",
    "RelatorioComparativoResult",
    "LucroRealSubmodalidadesEngine",
    "PlanejamentoTributarioEngine",
    "PlanejamentoTributarioService",
]
