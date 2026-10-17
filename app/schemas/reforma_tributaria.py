"""
Schemas Pydantic para a Reforma Tributária.
"""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
import uuid


class SimularReformaInput(BaseModel):
    cliente_id: Optional[str] = None
    regime: str = "LUCRO PRESUMIDO"
    setor_chave: Optional[str] = "GERAL"
    cnae: Optional[str] = None
    faturamento_servicos: float = 0.0
    faturamento_produtos: float = 0.0
    compras_insumos_com_credito: float = 0.0
    despesas_folha_salarios: float = 0.0
    percentual_b2b: float = 50.0
    percentual_compras_simples: float = 30.0
    aliquota_iss_atual: float = 5.0
    aliquota_icms_atual: float = 18.0
    aliquota_das_atual: float = 10.0
    aliquota_padrao_reforma: Optional[float] = 26.50
    cenario: str = "BASE"


class SalvarDossieInput(BaseModel):
    cliente_id: str
    regime_apurado: str
    setor_atuacao: Optional[str] = "GERAL"
    cnae_principal: Optional[str] = None
    competencia_base: Optional[str] = "LTM - Últimos 12 Meses"
    faturamento_anual_total: float = 0.0
    faturamento_servicos: float = 0.0
    faturamento_produtos: float = 0.0
    percentual_b2b: float = 50.0
    percentual_b2c: float = 50.0
    compras_insumos_com_credito: float = 0.0
    despesas_folha_salarios: float = 0.0
    percentual_compras_simples: float = 30.0
    aliquota_iss_atual: float = 5.0
    aliquota_icms_media_atual: float = 18.0
    dados_complementares: Optional[Dict[str, Any]] = None


class SalvarSnapshotInput(BaseModel):
    cliente_id: str
    titulo: str = "Diagnóstico Reforma Tributária"
    regime_apurado: str
    cenario_aplicado: str = "BASE"
    dados_entrada_snapshot: Dict[str, Any]
    resultado_consolidado: Dict[str, Any]
    cronograma_transicao: List[Dict[str, Any]]
    memoria_calculo: List[Dict[str, Any]]
    indicadores_credito: Optional[Dict[str, Any]] = None
    decisao_simples: Optional[Dict[str, Any]] = None
    status_aprovacao: str = "RASCUNHO"
    observacoes_internas: Optional[str] = None


class AtualizarParametrosInput(BaseModel):
    aliquota_cbs: float
    aliquota_ibs: float
    aliquota_total_padrao: float
    aliquota_otimista: float
    aliquota_estressada: float
    reducao_saude_educacao: float
    reducao_profissoes_regulamentadas: float
