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
    RelatorioComparativoEvolutivoResult,
)
from .lucro_real_submodalidades import LucroRealSubmodalidadesEngine
from .engine import PlanejamentoTributarioEngine

PlanejamentoTributarioService = PlanejamentoTributarioEngine

__all__ = [
    "DadosPlanejamentoInput",
    "BalanceteTrimestralInput",
    "CenarioTributarioResult",
    "SubmodalidadeRealResult",
    "RelatorioComparativoResult",
    "RelatorioComparativoEvolutivoResult",
    "LucroRealSubmodalidadesEngine",
    "PlanejamentoTributarioEngine",
    "PlanejamentoTributarioService",
]
