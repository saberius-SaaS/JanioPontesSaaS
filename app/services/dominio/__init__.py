"""
Facade do pacote app/services/dominio.
"""
from app.services.dominio.cdc_service import (
    processar_cdc_deltas,
    processar_reconciliacao_hash,
)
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
    buscar_empresas_dominio_similares,
    normalizar_cnpj,
    vincular_empresa_manual,
)
from app.services.dominio.monitoring_service import verificar_saude_dominio
from app.services.dominio.sync_cadastro_service import (
    aprovar_calibracao_cliente,
    aprovar_calibracao_em_lote,
    calibrar_sinais_competencia,
    listar_divergencias_cadastrais,
)
from app.services.dominio.obrigacoes_dinamicas_service import (
    executar_piloto_fatos_geradores,
    gerar_id_controle_deterministico,
    processar_fatos_geradores,
    registrar_apuracoes_fiscais,
    verificar_evidencias_read_only,
)
from app.services.dominio.analytical_ingestion_service import (
    fora_da_janela_estabilizacao,
    registrar_contabil_saldos,
    registrar_fiscal_resumo,
    registrar_folha_resumo,
)
from app.services.dominio.audit_engine import (
    executar_auditoria_preventiva,
    silenciar_achado,
)
from app.services.dominio.integration_modules_service import (
    alimentar_cfo_e_reforma_por_dominio,
    executar_inteligencia_continua_lote,
    gerar_relatorio_auditoria_pdf,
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
    "buscar_empresas_dominio_similares",
    "verificar_saude_dominio",
    "aprovar_calibracao_cliente",
    "aprovar_calibracao_em_lote",
    "calibrar_sinais_competencia",
    "listar_divergencias_cadastrais",
    "executar_piloto_fatos_geradores",
    "gerar_id_controle_deterministico",
    "processar_fatos_geradores",
    "registrar_apuracoes_fiscais",
    "verificar_evidencias_read_only",
    "fora_da_janela_estabilizacao",
    "registrar_fiscal_resumo",
    "registrar_contabil_saldos",
    "registrar_folha_resumo",
    "processar_cdc_deltas",
    "processar_reconciliacao_hash",
    "executar_auditoria_preventiva",
    "silenciar_achado",
    "alimentar_cfo_e_reforma_por_dominio",
    "executar_inteligencia_continua_lote",
    "gerar_relatorio_auditoria_pdf",
]
