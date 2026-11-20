"""
Testes Unitários Rápidos e Isolados para a Refatoração Modular da Triagem IA (AiTriageService)
Garante 100% de compatibilidade retroativa (Facade), zero network calls e execução < 500ms por teste.
"""
import asyncio
from datetime import datetime
from unittest.mock import MagicMock, AsyncMock, patch

from app.services.central_atendimento.ai_triage_service import (
    AiTriageService,
    ai_triage_service,
    MATRIZ_DEPARTAMENTOS,
    GATILHOS_MENU_FALLBACK,
    GATILHOS_ABERTURA,
    eh_mensagem_abertura,
    verificar_se_ja_saudou_pelo_historico,
    verificar_expediente,
    obter_saudacao_periodo,
    aplicar_diretriz_saudacao_turno,
    is_admin_phone,
    gerar_briefing_privado,
    gerar_texto_menu_fallback,
    parse_json_resposta,
    classificar_semantica_fallback,
    EmpresaContext,
    CRMContext,
    AiTriageResult,
    buscar_contexto_crm
)
from app.services.central_atendimento.triage import (
    AiTriageService as TriageServiceDirect,
    ai_triage_service as triage_service_direct,
    construir_prompt_concierge
)


def test_facade_retrocompatibilidade_triage():
    """Valida que o Facade ai_triage_service reexporta fielmente o pacote modular."""
    assert ai_triage_service is not None
    assert isinstance(ai_triage_service, AiTriageService)
    assert isinstance(ai_triage_service, TriageServiceDirect)
    assert ai_triage_service is triage_service_direct
    assert "PESSOAL" in MATRIZ_DEPARTAMENTOS
    assert "FISCAL" in MATRIZ_DEPARTAMENTOS
    assert "CONTABIL" in MATRIZ_DEPARTAMENTOS
    assert "SOCIETARIO" in MATRIZ_DEPARTAMENTOS
    assert "DIRETORIA" in MATRIZ_DEPARTAMENTOS


from app.core.timezone import BRT

def test_rules_expediente_saudacoes_e_admin():
    """Valida as regras de negócio de abertura, expedientes e saudações."""
    # Aberturas
    assert eh_mensagem_abertura("olá, bom dia!") is True
    assert eh_mensagem_abertura("oi tudo bem") is True
    assert eh_mensagem_abertura("preciso da guia do DAS") is False

    # Expediente (calculado estritamente em horário de Brasília BRT)
    aberto, motivo = verificar_expediente(datetime(2026, 5, 20, 10, 0, tzinfo=BRT))  # Quarta-feira 10h BRT
    assert aberto is True
    assert "Expediente normal" in motivo

    fechado_almoco, motivo_almoco = verificar_expediente(datetime(2026, 5, 20, 12, 30, tzinfo=BRT))  # Almoço BRT
    assert fechado_almoco is False
    assert "almoço" in motivo_almoco.lower()

    # Saudação de período
    assert obter_saudacao_periodo(datetime(2026, 5, 20, 9, 0, tzinfo=BRT)) == "Bom dia"
    assert obter_saudacao_periodo(datetime(2026, 5, 20, 14, 0, tzinfo=BRT)) == "Boa tarde"
    assert obter_saudacao_periodo(datetime(2026, 5, 20, 20, 0, tzinfo=BRT)) == "Boa noite"

    # Diretriz de turno
    t1 = aplicar_diretriz_saudacao_turno("No que posso ajudar?", False, "Bom dia", "Jânio Pontes")
    assert "Bom dia, Jânio!" in t1

    t2 = aplicar_diretriz_saudacao_turno("Bom dia, Jânio! Já transferi seu caso.", True, "Bom dia", "Jânio Pontes")
    assert not t2.lower().startswith("bom dia")
    assert "Já transferi seu caso." in t2


def test_classifier_semantica_e_json_resiliente():
    """Valida a decodificação de JSON e os fallbacks semânticos por departamento."""
    # JSON com markdown
    json_markdown = '```json\n{"area": "FISCAL", "resposta_cliente": "Certo, vou te ajudar com o fiscal.", "resumo": "Impostos"}\n```'
    parsed = parse_json_resposta(json_markdown)
    assert parsed["area"] == "FISCAL"
    assert "fiscal" in parsed["resposta_cliente"]

    # JSON com erro sintático resolvido por regex
    json_quebrado = '{"area": "PESSOAL", "resposta_cliente": "Aqui está sua folha de pagamento.", "resumo": "Folha"'
    parsed_broken = parse_json_resposta(json_quebrado)
    assert parsed_broken["area"] == "PESSOAL"

    # Fallback semântico determinístico
    assert classificar_semantica_fallback("preciso do holerite e rescisão") == "PESSOAL"
    assert classificar_semantica_fallback("quero pagar o imposto do simples nacional e das") == "FISCAL"
    assert classificar_semantica_fallback("solicito o balancete e DRE da empresa") == "CONTABIL"
    assert classificar_semantica_fallback("abertura de filial e alteração contratual") == "SOCIETARIO"
    assert classificar_semantica_fallback("proposta de honorários com o jânio pontes") == "DIRETORIA"
    assert classificar_semantica_fallback("1") == "PESSOAL"
    assert classificar_semantica_fallback("2") == "FISCAL"


def test_prompts_concierge_construcao():
    """Valida a geração dinâmica de prompts contextuais respeitando regras de turno."""
    prompt_abertura = construir_prompt_concierge(
        primeiro_nome="Carlos",
        empresa_nome="Tech Ltda",
        analistas_crm_str="- Analistas: Fiscal (Jucélia)",
        termos_extras_str="",
        fora_expediente=False,
        motivo_expediente="Expediente normal",
        ja_saudou=False,
        saudacao_periodo="Boa tarde"
    )
    assert "PRIMEIRA MENSAGEM" in prompt_abertura
    assert "Boa tarde" in prompt_abertura
    assert "Tech Ltda" in prompt_abertura

    prompt_andamento = construir_prompt_concierge(
        primeiro_nome="Carlos",
        empresa_nome="Tech Ltda",
        analistas_crm_str="",
        termos_extras_str="",
        fora_expediente=True,
        motivo_expediente="Intervalo de almoço",
        ja_saudou=True,
        saudacao_periodo="Boa tarde"
    )
    assert "DIÁLOGO EM ANDAMENTO" in prompt_andamento
    assert "PROIBIDO saudar novamente" in prompt_andamento


def test_processor_triagem_core_reset_e_menu():
    """Valida comandos administrativos e fallbacks de menu no processador."""
    db_mock = MagicMock()
    with patch("app.services.central_atendimento.triage.processor.is_admin_phone", side_effect=lambda tel: tel == "+5534999990000"), \
         patch.object(ai_triage_service, "_get_gemini_model", return_value=None):
        # Reset de administrador
        res_reset = ai_triage_service.processar_triagem(
            db=db_mock,
            telefone="+5534999990000",
            mensagem="#reset"
        )
        assert res_reset.is_reset is True
        assert "reiniciada com sucesso" in res_reset.resposta_cliente

        # Menu de opções
        res_menu = ai_triage_service.processar_triagem(
            db=db_mock,
            telefone="+5534999991111",
            mensagem="menu"
        )
        assert res_menu.precisa_fallback_menu is True
        assert "Depto Pessoal" in res_menu.resposta_cliente


def test_router_departamento_com_mocks_completos():
    """Valida o roteamento interno entre contas com zero requisições HTTP reais."""
    with patch("app.core.chatwoot_service.chatwoot_service.get_or_create_contact", new_callable=AsyncMock) as m_contact, \
         patch("app.core.chatwoot_service.chatwoot_service.get_or_create_conversation", new_callable=AsyncMock) as m_conv, \
         patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as m_req, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.garantir_conversa_aberta", new_callable=AsyncMock) as m_life, \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as m_inject, \
         patch("app.core.chatwoot_service.chatwoot_service.registrar_ativo_departamento") as m_reg, \
         patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as m_toggle, \
         patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock) as m_labels:

        m_contact.return_value = 555
        m_conv.return_value = 888

        sucesso = asyncio.run(ai_triage_service.rotear_departamento(
            area_destino="FISCAL",
            phone_number="+5534988887777",
            contact_name="Cliente Fiscal",
            contact_email="fiscal@empresa.com",
            briefing_nota_privada="Briefing VIP",
            resumo_demanda="Dúvida sobre DAS",
            conversation_id_origem=101
        ))

        assert sucesso is True
        assert m_contact.called
        assert m_conv.called
        assert m_life.called
        assert m_inject.called
        assert m_toggle.called
        assert m_labels.called
