"""
Serviço de Triagem com Inteligência Artificial Nativa (AiTriageService)
Central de Atendimento - Janio Pontes Contabilidade

Módulo Fachada (Facade) para retrocompatibilidade total com o pacote modular `triage`.
"""
from .triage import (
    AiTriageService,
    ai_triage_service,
    GATILHOS_MENU_FALLBACK,
    GATILHOS_ABERTURA,
    MATRIZ_DEPARTAMENTOS,
    eh_mensagem_abertura,
    verificar_se_ja_saudou_pelo_historico,
    verificar_expediente,
    obter_saudacao_periodo,
    aplicar_diretriz_saudacao_turno,
    is_admin_phone,
    gerar_briefing_privado,
    gerar_texto_menu_fallback,
    GATILHOS_AGRADECIMENTO_DESPEDIDA,
    eh_mensagem_agradecimento_ou_despedida,
    obter_resposta_despedida_cordial,
    construir_prompt_concierge,
    parse_json_resposta,
    classificar_semantica_fallback,
    rotear_departamento,
    processar_triagem_core,
    interceptar_e_processar_core,
    EmpresaContext,
    CRMContext,
    AiTriageResult,
    buscar_contexto_crm
)

__all__ = [
    "AiTriageService",
    "ai_triage_service",
    "GATILHOS_MENU_FALLBACK",
    "GATILHOS_ABERTURA",
    "MATRIZ_DEPARTAMENTOS",
    "eh_mensagem_abertura",
    "verificar_se_ja_saudou_pelo_historico",
    "verificar_expediente",
    "obter_saudacao_periodo",
    "aplicar_diretriz_saudacao_turno",
    "is_admin_phone",
    "gerar_briefing_privado",
    "gerar_texto_menu_fallback",
    "construir_prompt_concierge",
    "parse_json_resposta",
    "classificar_semantica_fallback",
    "rotear_departamento",
    "processar_triagem_core",
    "interceptar_e_processar_core",
    "EmpresaContext",
    "CRMContext",
    "AiTriageResult",
    "buscar_contexto_crm"
]
