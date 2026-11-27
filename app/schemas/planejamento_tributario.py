"""
Schemas Pydantic para o Módulo de Planejamento Tributário.
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class BalanceteTrimestralPayload(BaseModel):
    """Dados de entrada de um trimestre para apuração das submodalidades do Lucro Real."""
    trimestre: int = Field(..., ge=1, le=4, description="Número do trimestre (1, 2, 3 ou 4)")
    receita_bruta: float = Field(..., ge=0.0, description="Receita bruta do trimestre")
    cmv_csp: float = Field(0.0, ge=0.0, description="Custo de mercadorias ou serviços")
    despesas_pessoal: float = Field(0.0, ge=0.0, description="Folha de salários e pró-labore")
    despesas_operacionais: float = Field(0.0, ge=0.0, description="Despesas operacionais dedutíveis")
    lucro_liquido_contabil: Optional[float] = Field(None, description="Lucro contábil líquido apurado")


class SubmodalidadesTrimestraisInput(BaseModel):
    """Payload contendo os trimestres para cálculo de submodalidades do Lucro Real."""
    trimestres: List[BalanceteTrimestralPayload]
    tipo_atividade: Optional[str] = "SERVICOS_GERAIS"
    aliquota_iss: Optional[float] = 0.05
    aliquota_icms_efetiva: Optional[float] = 0.04
    aliquota_cpp_patronal: Optional[float] = 0.288
    prejuizo_acumulado_anterior: Optional[float] = 0.0


class SimularComparativoManualInput(BaseModel):
    """Entrada manual para simulação rápida sem depender de coleta prévia."""
    receita_bruta_anual: float = Field(..., ge=0.0)
    despesas_pessoal_anual: float = Field(..., ge=0.0)
    cmv_csp_anual: float = Field(0.0, ge=0.0)
    despesas_operacionais_anual: float = Field(0.0, ge=0.0)
    lucro_liquido_contabil: Optional[float] = None
    tributos_pagos_atual: Optional[float] = None
    regime_atual: Optional[str] = None
    tipo_atividade: str = "SERVICOS_GERAIS"
    aliquota_iss: float = 0.05
    aliquota_icms_efetiva: float = 0.04
    prejuizo_acumulado_anterior: float = 0.0


class PrejuizoFiscalManualInput(BaseModel):
    """Payload para gravação e sobreposição manual de Prejuízos Fiscais / Base Negativa de CSLL."""
    prejuizo_acumulado: float = Field(..., ge=0.0, description="Saldo real apurado na Parte B do LALUR/LACS")
    origem_ajuste: Optional[str] = "MANUAL_COMPARATIVO"

