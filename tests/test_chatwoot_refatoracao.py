"""
Testes Unitários Rápidos e Isolados para a Refatoração Modular do ChatwootService
Garante 100% de compatibilidade retroativa (Facade), zero network calls e execução < 500ms por teste.
"""
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch

from app.core.chatwoot_service import (
    ChatwootService,
    chatwoot_service,
    _normalize_phone,
    _phones_match,
    _get_phone_search_variants,
    extract_conversations_payload,
    extract_phone_from_contact_info,
    extract_phone_from_conversation,
    ChatwootClientBase
)
from app.services.chatwoot import (
    ChatwootService as DirectChatwootService,
    chatwoot_service as direct_chatwoot_service
)


def test_facade_retrocompatibilidade_chatwoot():
    """Valida que o Facade app.core.chatwoot_service reexporta fielmente o pacote modular."""
    assert chatwoot_service is not None
    assert isinstance(chatwoot_service, ChatwootService)
    assert isinstance(chatwoot_service, DirectChatwootService)
    assert isinstance(chatwoot_service, ChatwootClientBase)
    assert direct_chatwoot_service is chatwoot_service


def test_helpers_telefones_e_parsing():
    """Valida funções de normalização, matching de 9º dígito e busca por variações."""
    # Normalização E.164
    assert _normalize_phone("34999721001") == "+5534999721001"
    assert _normalize_phone("+5534999721001") == "+5534999721001"
    assert _normalize_phone("") is None

    # Matching flexível com e sem 9º dígito
    assert _phones_match("+5534999721001", "34999721001") is True
    assert _phones_match("+553499721001", "34999721001") is True
    assert _phones_match("+5534999721001", "+5511999721001") is False

    # Variações de busca
    variants = _get_phone_search_variants("+5534999721001")
    assert "5534999721001" in variants
    assert "34999721001" in variants

    # Extração de payloads
    assert extract_conversations_payload([{"id": 1}]) == [{"id": 1}]
    assert extract_conversations_payload({"payload": [{"id": 2}]}) == [{"id": 2}]
    assert extract_conversations_payload({"data": {"payload": [{"id": 3}]}}) == [{"id": 3}]
    assert extract_conversations_payload(None) == []

    # Extração de telefone de contato e conversa
    assert extract_phone_from_contact_info({"phone_number": "+5534999990000"}) == "+5534999990000"
    assert extract_phone_from_contact_info({"payload": {"contact": {"phone_number": "+5534988880000"}}}) == "+5534988880000"
    assert extract_phone_from_conversation({"meta": {"sender": {"phone_number": "+5534977770000"}}}) == "+5534977770000"
    assert extract_phone_from_conversation({"contact": {"phone_number": "+5534966660000"}}) == "+5534966660000"


def test_client_caches_e_departamento_ativo():
    """Valida o registro e expiração de cache de departamento ativo e conversas recentes."""
    # Conversas recentes
    chatwoot_service.registrar_conversa_cache(1001, {"id": 1001, "status": "open"})
    assert chatwoot_service.obter_conversa_cache(1001) == {"id": 1001, "status": "open"}

    # Última conta 1
    chatwoot_service.registrar_ultima_conta_1({"id": 2002, "account_id": 1})
    assert chatwoot_service.obter_ultima_conta_1() == {"id": 2002, "account_id": 1}

    # Ativo departamento por telefone
    phone = "+5534999721001"
    chatwoot_service.registrar_ativo_departamento(phone, account_id=2, conversation_id=5555)
    ativo = chatwoot_service.obter_ativo_departamento(phone)
    assert ativo is not None
    assert ativo["account_id"] == 2
    assert ativo["conversation_id"] == 5555

    # Limpeza
    chatwoot_service.limpar_ativo_departamento(phone)
    assert chatwoot_service.obter_ativo_departamento(phone) is None


def test_contacts_operacoes_com_mock():
    """Valida operações de contato sem realizar requisições HTTP reais."""
    with patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as m_req:
        # 1. Contato já existente
        m_req.return_value = {"payload": [{"id": 42, "name": "Cliente Teste", "phone_number": "+5534999721001"}]}
        cid = asyncio.run(chatwoot_service.get_or_create_contact("Cliente Teste", "teste@teste.com", "+5534999721001"))
        assert cid == 42

        # 2. Listagem de agentes
        m_req.return_value = {"payload": [{"id": 7, "name": "Jânio Pontes", "email": "janio@janiopontes.com.br"}]}
        agent_id = asyncio.run(chatwoot_service.get_agent_by_email("janio@janiopontes.com.br"))
        assert agent_id == 7

        # 3. Listagem paginada de contatos
        m_req.return_value = {"payload": [{"id": 1}, {"id": 2}]}  # Menor que 15, encerra paginação
        contatos = asyncio.run(chatwoot_service.list_all_contacts(account_id=1))
        assert len(contatos) == 2


def test_conversations_operacoes_com_mock():
    """Valida criação, busca e gerenciamento de status de conversas com zero network calls."""
    with patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as m_req:
        # Conversa existente no inbox
        m_req.return_value = {"payload": [{"id": 99, "inbox_id": 1, "status": "open"}]}
        conv_id = asyncio.run(chatwoot_service.get_or_create_conversation(contact_id=42, account_id=1, inbox_id=1))
        assert conv_id == 99

        # Toggle status
        m_req.return_value = {"payload": {"success": True, "current_status": "resolved"}}
        ok_status = asyncio.run(chatwoot_service.toggle_conversation_status(99, status="resolved", account_id=1))
        assert ok_status is True

        # Atribuição de agente
        m_req.return_value = {"id": 99, "assignee_id": 7}
        ok_assign = asyncio.run(chatwoot_service.assign_to_agent_id(99, agent_id=7, account_id=1))
        assert ok_assign is True

        # Marcar como lida
        m_req.return_value = {"success": True}
        ok_read = asyncio.run(chatwoot_service.mark_conversation_as_read(99, account_id=1))
        assert ok_read is True

        # Toggle typing status
        m_req.return_value = {"success": True}
        ok_typing = asyncio.run(chatwoot_service.toggle_typing_status(99, typing_status="on", account_id=1))
        assert ok_typing is True

        # Reabertura de conversa resolvida existente no inbox
        m_req.side_effect = [
            {"payload": [{"id": 105, "inbox_id": 1, "status": "resolved"}]},
            {"payload": {"success": True, "current_status": "open"}}
        ]
        conv_id_reopen = asyncio.run(chatwoot_service.get_or_create_conversation(contact_id=42, account_id=1, inbox_id=1))
        assert conv_id_reopen == 105


def test_messages_e_webhooks_com_mock():
    """Valida envio de mensagens, templates Meta e injeção de webhook com zero network calls."""
    with patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as m_req, \
         patch.object(chatwoot_service, "assign_to_default_agent", new_callable=AsyncMock) as m_assign, \
         patch.object(chatwoot_service, "add_conversation_labels", new_callable=AsyncMock) as m_label:

        m_req.return_value = {"id": 1234, "content": "Olá mundo"}
        enviou = asyncio.run(chatwoot_service.send_message(conversation_id=99, content="Olá mundo"))
        assert enviou is True
        assert m_assign.called
        assert m_label.called

    # Injeção de webhook Meta
    mock_client = AsyncMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_client.post.return_value = mock_resp

    with patch.object(chatwoot_service, "_get_client", return_value=mock_client):
        ok_inject = asyncio.run(chatwoot_service.inject_incoming_whatsapp_message(
            inbox_phone_number="+5534999990001",
            customer_phone="+5534999721001",
            customer_name="Cliente Teste",
            content="Demanda inicial"
        ))
        assert ok_inject is True
