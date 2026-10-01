import asyncio
import pytest
from unittest.mock import AsyncMock, patch

from app.services.central_atendimento.command_service import command_service
from app.services.central_atendimento.relay_service import relay_service


def test_command_service_detecta_e_executa_atalho_fiscal():
    payload = {
        "event": "message_created",
        "message_type": "outgoing",
        "content": "#f",
        "account": {"id": 4},
        "sender": {"id": 10, "type": "User", "name": "Atendente Teste"},
        "conversation": {
            "id": 501,
            "account_id": 4,
            "meta": {"sender": {"phone_number": "+5534999991234", "name": "Cliente Fiscal"}}
        }
    }

    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock) as mock_labels, \
         patch("app.core.chatwoot_service.chatwoot_service.get_or_create_contact", new_callable=AsyncMock) as mock_ct, \
         patch("app.core.chatwoot_service.chatwoot_service.get_or_create_conversation", new_callable=AsyncMock) as mock_conv, \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
         patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock) as mock_msgs:

        mock_req.return_value = {"id": 1}
        mock_labels.return_value = True
        mock_ct.return_value = 881
        mock_conv.return_value = 992
        mock_inject.return_value = True
        mock_toggle.return_value = True
        mock_msgs.return_value = []

        sucesso = asyncio.run(command_service.verificar_e_executar_atalho_chat(payload))

        assert sucesso is True
        mock_labels.assert_any_call(501, ["transferir_fiscal"], account_id=4)
        mock_toggle.assert_any_call(992, status="open", account_id=5)  # Fiscal é Conta 5
        mock_toggle.assert_any_call(501, status="resolved", account_id=4)


def test_relay_service_mensagem_recebida_na_conta1_encaminha_para_depto():
    payload = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "Olá, segue o documento solicitado",
        "account": {"id": 1},
        "sender": {"id": 99, "type": "Contact", "name": "Cliente Silva", "phone_number": "+5534999991234"},
        "conversation": {
            "id": 100,
            "account_id": 1,
            "status": "open",
            "labels": []
        }
    }

    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", new_callable=AsyncMock) as mock_find, \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.garantir_conversa_aberta", new_callable=AsyncMock) as mock_open:

        mock_req.return_value = []
        async def side_effect_find(phone, acc_id):
            if acc_id == 5:  # Fiscal
                return 705
            return None

        mock_find.side_effect = side_effect_find
        mock_inject.return_value = True
        mock_open.return_value = True

        sucesso = asyncio.run(relay_service.processar_mensagem_incoming(payload))

        assert sucesso is True
        mock_inject.assert_called_once()
        mock_open.assert_any_call(705, account_id=5)
        mock_open.assert_any_call(100, account_id=1)

