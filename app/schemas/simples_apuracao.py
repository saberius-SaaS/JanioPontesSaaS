"""Contratos Pydantic para apuração, auditoria e liberação do PGDAS-D (Simples Nacional)."""
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class SimplesReceitaAnexoItem(BaseModel):
    anexo: str = Field(..., description="Anexo do Simples: I, II, III, IV ou V")
    receita_mes: Decimal = Field(default=Decimal("0.00"), ge=0)
    sujeita_fator_r: bool = False
    secao: Optional[int] = None
    tabela: Optional[int] = None
    tipo_receita: Optional[str] = None
    aliquota_efetiva_dominio: Optional[Decimal] = Field(default=None, ge=0)
    das_dominio_item: Optional[Decimal] = Field(default=None, ge=0)


class SimplesCalculoInput(BaseModel):
    cliente_id: UUID
    competencia: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    codi_emp: Optional[str] = None
    rbt12: Decimal = Field(default=Decimal("0.00"), ge=0)
    folha_12m: Decimal = Field(default=Decimal("0.00"), ge=0)
    itens_receita: List[SimplesReceitaAnexoItem] = Field(default_factory=list)
    das_dominio: Optional[Decimal] = Field(default=None, ge=0)
    media_receita_3m: Optional[Decimal] = Field(default=None, ge=0)
    receita_declarada_cruzada: Optional[Decimal] = Field(default=None, ge=0)


class TravaAuditoriaResultado(BaseModel):
    codigo: str
    titulo: str
    severidade: str  # OK | ALERTA | BLOQUEIO
    o_que_aconteceu: str
    impacto_valor: Decimal = Decimal("0.00")
    o_que_fazer: str
    aprovada: bool


class SimplesMemoriaItem(BaseModel):
    anexo_original: str
    anexo_aplicado: str
    receita_mes: Decimal
    faixa: int
    aliquota_nominal: Decimal
    parcela_deduzir: Decimal
    aliquota_efetiva: Decimal
    das_item: Decimal
    secao: Optional[int] = None
    tabela: Optional[int] = None
    tipo_receita: Optional[str] = None
    origem_calculo: str = "LC123_CHEIA"


class SimplesCalculoOutput(BaseModel):
    competencia: str
    receita_bruta_mes: Decimal
    rbt12: Decimal
    folha_12m: Decimal
    fator_r: Optional[Decimal] = None
    anexo_principal: Optional[str] = None
    aliquota_efetiva: Decimal = Decimal("0.00")
    das_calculado: Decimal = Decimal("0.00")
    itens_memoria: List[SimplesMemoriaItem] = Field(default_factory=list)
    travas: List[TravaAuditoriaResultado] = Field(default_factory=list)
    status_sugerido: str = "PRONTO"
    bloqueado_motivo: Optional[str] = None


class SimplesLiberacaoLoteRequest(BaseModel):
    apuracao_ids: List[UUID] = Field(..., min_length=1)
    observacao: Optional[str] = None


class SimplesLiberacaoLoteResponse(BaseModel):
    liberados: int
    ignorados: int
    detalhes: List[Dict[str, Any]] = Field(default_factory=list)
