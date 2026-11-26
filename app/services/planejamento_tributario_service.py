"""
Fachada (Facade) para o Serviço de Planejamento Tributário.
Mantém 100% de compatibilidade retroativa com todos os módulos, rotas e testes do SaaS.
"""
from app.services.planejamento_tributario import (
    DadosPlanejamentoInput,
    BalanceteTrimestralInput,
    CenarioTributarioResult,
    SubmodalidadeRealResult,
    RelatorioComparativoResult,
    RelatorioComparativoEvolutivoResult,
    LucroRealSubmodalidadesEngine,
    PlanejamentoTributarioEngine,
    PlanejamentoTributarioService,
)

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
