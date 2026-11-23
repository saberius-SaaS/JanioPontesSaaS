"""
Testes Unitários Automatizados - Contexto Recente e Continuidade Inteligente na Triagem
Rigor: Zero chamadas HTTP reais, 100% síncronos (def test_...), < 500ms por teste.
"""
import asyncio
import uuid
from unittest.mock import AsyncMock, patch, MagicMock
import pytest

from app.core.timezone import agora_br
from app.models.contato import Contato
from app.models.cliente import Cliente
from app.core.config import settings
from app.services.central_atendimento.ai_triage_service import (
    ai_triage_service,
    AiTriageService
)
from app.services.central_atendimento.relay_service import relay_service


@pytest.fixture(autouse=True)
def mock_gemini_default():
    """Garante que o Gemini externo não realize I/O nos testes unitários."""
    with patch.object(ai_triage_service, "_get_gemini_model", return_value=None):
        yield


def test_triagem_com_depto_recente_saudacao_contextualizada(db):
    """
    Testa se uma mensagem de abertura/saudação ('Olá') para um cliente com atendimento
    recente encerrado (<24h) gera um acolhimento contextualizado mencionando o setor anterior.
    """
    tenant_id = uuid.uuid4()
    cli = Cliente(id=uuid.uuid4(), tenant_id=tenant_id, cliente="Empresa Teste Ltda", status="ATIVO")
    db.add(cli)
    db.commit()

    ct = Contato(id=uuid.uuid4(), tenant_id=tenant_id, nome="Ana Paula", telefone="+5534991118888", cliente_id=cli.id)
    db.add(ct)
    db.commit()

    resultado = ai_triage_service.processar_triagem(
        db=db,
        telefone="+5534991118888",
        mensagem="Olá, boa tarde!",
        depto_recente="FISCAL"
    )

    assert resultado.area_destino is None
    assert "Departamento Fiscal" in resultado.resposta_cliente
    assert "continuar tratando daquele assunto" in resultado.resposta_cliente
    assert "nova demanda" in resultado.resposta_cliente


def test_triagem_com_depto_recente_confirmacao_continuidade(db):
    """
    Testa se a confirmação do cliente ('sim', 'continuar') reconecta diretamente ao setor recente.
    """
    resultado_sim = ai_triage_service.processar_triagem(
        db=db,
        telefone="+5534991118888",
        mensagem="Sim, quero continuar",
        depto_recente="PESSOAL"
    )

    assert resultado_sim.area_destino == "PESSOAL"
    assert "Departamento Pessoal" in resultado_sim.resposta_cliente
    assert "reconectando" in resultado_sim.resposta_cliente.lower()
    assert resultado_sim.briefing_nota_privada is not None
    assert "Departamento Pessoal" in resultado_sim.briefing_nota_privada


def test_triagem_com_depto_recente_nova_demanda_outro_setor(db):
    """
    Testa se uma nova demanda explícita para outro setor (ex: Folha/Pessoal após Fiscal)
    é classificada para o novo setor competente e não fica presa no setor antigo.
    """
    resultado_novo = ai_triage_service.processar_triagem(
        db=db,
        telefone="+5534991118888",
        mensagem="Preciso da folha de pagamento e do holerite dos funcionários",
        depto_recente="FISCAL"
    )

    assert resultado_novo.area_destino == "PESSOAL"
    assert "Departamento Pessoal" in resultado_novo.resposta_cliente
    assert "Histórico Recente (<24h): Atendimento anterior no setor Fiscal" in resultado_novo.briefing_nota_privada


def test_triagem_com_depto_recente_escolha_direta_contabil(db):
    """
    Testa se o cliente escolhendo diretamente 'Contábil' após encerramento do Fiscal
    é classificado para o Contábil com área_destino='CONTABIL'.
    """
    resultado = ai_triage_service.processar_triagem(
        db=db,
        telefone="+5534991118888",
        mensagem="Contábil",
        depto_recente="FISCAL"
    )

    assert resultado.area_destino == "CONTABIL"
    assert "Departamento Contábil" in resultado.resposta_cliente
    assert "Histórico Recente (<24h): Atendimento anterior no setor Fiscal" in resultado.briefing_nota_privada


def test_relay_service_atendimento_encerrado_delega_para_ia(db):
    """
    Valida que quando um cliente possui atendimento recente no departamento com status 'resolved',
    o relay_service NÃO reabre às cegas no departamento, mas delega para a IA com context depto_recente.
    """
    payload = {
        "event": "message_created",
        "id": 88001,
        "message_type": "incoming",
        "content": "Olá!",
        "account": {"id": settings.CHATWOOT_ACCOUNT_ID},
        "sender": {
            "id": 99,
            "type": "Contact",
            "name": "Carlos Silveira",
            "phone_number": "+5534998765432"
        },
        "conversation": {
            "id": 1200,
            "account_id": settings.CHATWOOT_ACCOUNT_ID,
            "status": "pending",
            "labels": []
        }
    }

    # Simula que no departamento Fiscal houve uma conversa recente mas já encerrada (resolved)
    async def mock_find_latest(phone, dept_acc, max_age_seconds=86400):
        if dept_acc == settings.CHATWOOT_ACCOUNT_FISCAL:
            return {
                "id": 4500,
                "is_recent": True,
                "status": "resolved",
                "activity_time": 1700000000
            }
        return None

    with patch.object(settings, "AI_TRIAGE_ENABLED", True), \
         patch.object(settings, "AI_TRIAGE_WHITELIST_ONLY", False), \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", new_callable=AsyncMock, return_value=None), \
         patch("app.core.chatwoot_service.chatwoot_service.obter_ativo_departamento", return_value=None), \
         patch("app.core.chatwoot_service.chatwoot_service.find_latest_conversation_by_phone", side_effect=mock_find_latest), \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
         patch.object(ai_triage_service, "interceptar_e_processar", new_callable=AsyncMock, return_value=True) as mock_intercept:

        resultado = asyncio.run(relay_service.processar_mensagem_incoming(payload, db=db))

        assert resultado is True
        # NÃO deve injetar direto no depto porque estava resolved
        mock_inject.assert_not_called()
        # DEVE ter delegado para a IA com depto_recente="FISCAL"
        mock_intercept.assert_called_once()
        assert mock_intercept.call_args.kwargs.get("depto_recente") == "FISCAL"


def test_relay_service_atendimento_aberto_mantem_roteamento_direto(db):
    """
    Valida que quando um cliente possui atendimento ABERTO no departamento,
    o relay_service continua roteando direto para o atendente sem acionar a IA.
    """
    payload = {
        "event": "message_created",
        "id": 88002,
        "message_type": "incoming",
        "content": "Estou enviando o arquivo",
        "account": {"id": settings.CHATWOOT_ACCOUNT_ID},
        "sender": {
            "id": 99,
            "type": "Contact",
            "name": "Carlos Silveira",
            "phone_number": "+5534998765432"
        },
        "conversation": {
            "id": 1201,
            "account_id": settings.CHATWOOT_ACCOUNT_ID,
            "status": "pending",
            "labels": []
        }
    }

    # Simula conversa aberta na Conta 3
    async def mock_find_open(phone, dept_acc, only_open=True):
        if dept_acc == 3:
            return 4501
        return None

    with patch.object(settings, "AI_TRIAGE_ENABLED", True), \
         patch.object(settings, "AI_TRIAGE_WHITELIST_ONLY", False), \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", side_effect=mock_find_open), \
         patch("app.core.chatwoot_service.chatwoot_service.obter_ativo_departamento", return_value=None), \
         patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock, return_value={"payload": {"status": "open", "last_activity_at": 1700000000}}), \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
         patch.object(ai_triage_service, "interceptar_e_processar", new_callable=AsyncMock) as mock_intercept:

        resultado = asyncio.run(relay_service.processar_mensagem_incoming(payload, db=db))

        assert resultado is True
        # Deve ter injetado diretamente no departamento
        mock_inject.assert_called_once()
        # A IA NÃO deve ser chamada durante atendimento aberto com o atendente
        mock_intercept.assert_not_called()
