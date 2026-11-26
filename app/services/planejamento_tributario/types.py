"""
Tipos e estruturas de dados para o Planejamento Tributário.
"""
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional


@dataclass
class BalanceteTrimestralInput:
    """Dados de um trimestre específico para apuração de submodalidades do Lucro Real."""
    trimestre: int  # 1, 2, 3 ou 4
    receita_bruta: float
    cmv_csp: float = 0.0
    despesas_pessoal: float = 0.0
    despesas_operacionais: float = 0.0
    lucro_liquido_contabil: Optional[float] = None


@dataclass
class DadosPlanejamentoInput:
    """Dados de entrada consolidados para o planejamento tributário."""
    receita_bruta_anual: float
    despesas_pessoal_anual: float  # Salários, encargos e pró-labore
    cmv_csp_anual: float = 0.0     # Custo Mercadorias Vendidas / Custo Serviços
    despesas_operacionais_anual: float = 0.0
    lucro_liquido_contabil: Optional[float] = None
    tributos_pagos_atual: Optional[float] = None
    regime_atual: Optional[str] = None  # "SIMPLES", "LUCRO PRESUMIDO", "LUCRO REAL"
    tipo_atividade: str = "SERVICOS_GERAIS"  # COMERCIO, INDUSTRIA, SERVICOS_GERAIS, SERVICOS_INTELECTUAIS, SERVICOS_ANEXO_IV
    aliquota_iss: float = 0.05      # 5% padrão municipal
    aliquota_icms_efetiva: float = 0.04  # 4% a 18% estimada
    aliquota_cpp_patronal: float = 0.288  # 28,8% (20% patronal + 3% RAT + 5,8% Terceiros)
    ano_vigencia: int = 2026        # Ano de vigência tributária (2026, 2027, etc.)
    balancetes_trimestrais: Optional[List[BalanceteTrimestralInput]] = None
    prejuizo_acumulado_anterior: float = 0.0  # Saldo de prejuízos fiscais / base negativa acumulados (trava dos 30%)


@dataclass
class CenarioTributarioResult:
    """Resultado detalhado de um regime tributário."""
    regime: str
    elegivel: bool
    motivo_inelegibilidade: Optional[str] = None
    faturamento_base: float = 0.0
    tributos_sobre_faturamento: float = 0.0
    irpj: float = 0.0
    csll: float = 0.0
    inss_patronal_folha: float = 0.0
    total_tributos: float = 0.0
    aliquota_efetiva: float = 0.0
    ano_vigencia: int = 2026
    detalhes: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SubmodalidadeRealResult:
    """Resultado comparativo entre Lucro Real Trimestral e Anual por Estimativa."""
    modalidade_recomendada: str
    total_trimestral: float
    total_anual_estimativa: float
    diferenca_economia: float
    houve_prejuizo_trimestral: bool
    impacto_trava_30_pct: float
    trimestres_detalhes: List[Dict[str, Any]]
    justificativa_tecnica: str


@dataclass
class RelatorioComparativoResult:
    """Resultado consolidado do comparativo tributário para um determinado ano."""
    cenarios: Dict[str, CenarioTributarioResult]
    regime_recomendado: str
    economia_anual_estimada: float
    percentual_economia: float
    fator_r: float
    diagnostico_fator_r: Dict[str, Any]
    alerta_estrategico: str
    ano_vigencia: int = 2026
    solicitar_balancetes_trimestrais: bool = False
    orientacao_balancetes_trimestrais: Optional[str] = None
    submodalidade_lucro_real: Optional[SubmodalidadeRealResult] = None


@dataclass
class RelatorioComparativoEvolutivoResult:
    """Resultado com dois quadros lado a lado: Ano Atual vs Ano Seguinte (Reforma Tributária)."""
    ano_atual: int
    ano_seguinte: int
    crescimento_receita_pct: float
    quadro_ano_atual: RelatorioComparativoResult
    quadro_ano_seguinte: RelatorioComparativoResult
    houve_virada_regime: bool
    regime_atual_vencedor: str
    regime_seguinte_vencedor: str
    diferenca_economia_evolucao: float
    diagnostico_transicao: str
