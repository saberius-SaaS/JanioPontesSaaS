"""
Facade do pacote app/services/dominio.
"""
from app.services.dominio.hmac_auth import (
    NonceReplayStore,
    compute_canonical_signature,
    get_dominio_hmac_secret,
    verify_agent_hmac_request,
)
from app.services.dominio.ingestion_service import (
    confirmar_comando,
    enfileirar_comando,
    ingerir_lote,
    registrar_heartbeat,
)
from app.services.dominio.vinculo_service import (
    auto_vincular_por_lote_cadastro,
    normalizar_cnpj,
    vincular_empresa_manual,
)
from app.services.dominio.monitoring_service import verificar_saude_dominio
from app.services.dominio.sync_cadastro_service import (
    aprovar_calibracao_cliente,
    calibrar_sinais_competencia,
    listar_divergencias_cadastrais,
)
from app.services.dominio.obrigacoes_dinamicas_service import (
    gerar_id_controle_deterministico,
    processar_fatos_geradores,
    registrar_apuracoes_fiscais,
    verificar_evidencias_read_only,
)

__all__ = [
    "NonceReplayStore",
    "compute_canonical_signature",
    "get_dominio_hmac_secret",
    "verify_agent_hmac_request",
    "registrar_heartbeat",
    "ingerir_lote",
    "confirmar_comando",
    "enfileirar_comando",
    "normalizar_cnpj",
    "vincular_empresa_manual",
    "auto_vincular_por_lote_cadastro",
    "verificar_saude_dominio",
    "aprovar_calibracao_cliente",
    "calibrar_sinais_competencia",
    "listar_divergencias_cadastrais",
    "gerar_id_controle_deterministico",
    "processar_fatos_geradores",
    "registrar_apuracoes_fiscais",
    "verificar_evidencias_read_only",
]
