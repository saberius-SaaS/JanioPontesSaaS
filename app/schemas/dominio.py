"""
Contratos Pydantic v2 da Integração Janio Pontes SaaS <-> Domínio Sistemas.
"""
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
import uuid

from pydantic import BaseModel, Field

ALLOWED_QUERY_IDS = (
    "Q01_CDC_AUDADOS_DELTAS",
    "Q02_EMPRESAS_CADASTRO_REGIME",
    "Q03_SINAIS_COMPETENCIA",
    "Q04_FISCAL_RESUMO_TRIBUTARIO",
    "Q05_APURACOES_GUIAS",
    "Q06_CONTABIL_SALDOS_MES",
    "Q07_FOLHA_AGREGADA_MES",
    "Q08_CHECK_PARTICAO_HASH",
    "Q09_FISCAL_DOCS_AUDITORIA",
    "Q10_FISCAL_CANCELADAS_DENEGADAS",
    "Q11_FISCAL_SERVICOS_RETENCOES",
    "Q12_ICMS_SALDO_CREDOR_ANTERIOR",
    "Q13_FISCAL_PRODUTOS_ST",
    "Q14_SIMPLES_APURACAO_MENSAL",
    "Q15_SIMPLES_RBT12_ANTERIOR",
    "Q16_SIMPLES_FOLHA_ANTERIOR",
    "Q17_SIMPLES_MONOFASICO",
    "Q18_ICMS_AJUSTES_APURACAO",
    "Q19_OBRIGACOES_TRANSMISSOES_STATUS",
)

ALLOWED_COMMANDS = (
    "SYNC_CADASTRO",
    "SYNC_COMPETENCIA",
    "PREVIA_SYNC_COMPETENCIA",
    "RECONCILIAR_PARTICAO",
    "DIAGNOSTICO_SAUDE",
    "CARGA_ENTRADA_ST_6M",
)


class HeartbeatRequest(BaseModel):
    hostname: Optional[str] = Field(default=None, max_length=120)
    versao_agente: Optional[str] = Field(default=None, max_length=30)
    versao_sybase: Optional[str] = Field(default=None, max_length=60)
    status_sybase: Literal["OK", "DEGRADADO", "ERRO"] = "OK"
    latencia_ms: Optional[int] = Field(default=None, ge=0)
    ultimo_seq_audados: int = Field(default=0, ge=0)
    fila_spooler: int = Field(default=0, ge=0)
    metadados: Optional[Dict[str, Any]] = None


class ComandoOut(BaseModel):
    id: uuid.UUID
    comando: str
    parametros: Optional[Dict[str, Any]] = None
    criado_em: datetime


class HeartbeatResponse(BaseModel):
    status: str = "OK"
    agente_id: uuid.UUID
    servidor_hora_utc: datetime
    comandos_pendentes: List[ComandoOut] = Field(default_factory=list)


class IngestRequest(BaseModel):
    batch_uuid: uuid.UUID
    query_id: str = Field(..., max_length=60)
    competencia: Optional[str] = Field(default=None, max_length=10)
    particao_hash: Optional[str] = Field(default=None, max_length=64)
    tempo_ms: Optional[int] = Field(default=None, ge=0)
    records: List[Dict[str, Any]] = Field(default_factory=list, max_length=1000)


class IngestResponse(BaseModel):
    batch_uuid: uuid.UUID
    accepted_count: int
    idempotent_replay: bool = False
    status: str


class CommandAckRequest(BaseModel):
    status: Literal["CONCLUIDO", "ERRO"]
    resultado: Optional[Dict[str, Any]] = None
    erro_mensagem: Optional[str] = Field(default=None, max_length=2000)


class CommandAckResponse(BaseModel):
    comando_id: uuid.UUID
    status: str


class AgenteCreateRequest(BaseModel):
    nome: str = Field(..., min_length=2, max_length=100)
    hostname: Optional[str] = Field(default=None, max_length=120)
    secret_id: Optional[str] = Field(default=None, max_length=120)


class ComandoCreateRequest(BaseModel):
    agente_id: uuid.UUID
    comando: Literal[
        "SYNC_CADASTRO",
        "SYNC_COMPETENCIA",
        "PREVIA_SYNC_COMPETENCIA",
        "RECONCILIAR_PARTICAO",
        "DIAGNOSTICO_SAUDE",
        "CARGA_ENTRADA_ST_6M",
    ]
    parametros: Optional[Dict[str, Any]] = None


class VinculoCreateRequest(BaseModel):
    cliente_id: uuid.UUID
    codi_emp: int = Field(..., gt=0)
    cnpj: str = Field(..., min_length=11, max_length=20)
    razao_social_dominio: Optional[str] = Field(default=None, max_length=255)
    situacao_dominio: Optional[str] = Field(default=None, max_length=20)
    regime_dominio: Optional[str] = Field(default=None, max_length=50)
    bloquear_sobrescrita_manual: bool = False


class AprovarLoteRequest(BaseModel):
    vinculo_ids: Optional[List[uuid.UUID]] = None
    aplicar_status: bool = True
    aplicar_regime: bool = True
