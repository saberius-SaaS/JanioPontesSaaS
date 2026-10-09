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
        async def side_effect_find(phone, acc_id, *args, **kwargs):
            if acc_id == 5:  # Fiscal
                return 705
            return None

        mock_find.side_effect = side_effect_find
        mock_inject.return_value = True
        mock_open.return_value = True

        sucesso = asyncio.run(relay_service.processar_mensagem_incoming(payload))

        assert sucesso is True
        mock_inject.assert_called_once()
        mock_open.assert_any_call(705, account_id=5, phone_number="+5534999991234")


def test_ensure_main_account_bot_lock_fecha_conversas_antigas():
    from app.core.chatwoot_service import chatwoot_service
    
    with patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as mock_req, \
         patch.object(chatwoot_service, "toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch.object(chatwoot_service, "assign_to_default_agent", new_callable=AsyncMock) as mock_assign, \
         patch.object(chatwoot_service, "add_conversation_labels", new_callable=AsyncMock) as mock_labels:

        async def mock_req_handler(method, endpoint, *args, **kwargs):
            if "contacts/search" in endpoint:
                return {"payload": [{"id": 10, "phone_number": "+5534999991234"}]}
            if "contacts/10/conversations" in endpoint:
                return {"payload": [
                    {"id": 100, "inbox_id": 1, "status": "resolved"},
                    {"id": 105, "inbox_id": 1, "status": "open"},
                    {"id": 110, "inbox_id": 1, "status": "open"},
                ]}
            return {"payload": []}

        mock_req.side_effect = mock_req_handler
        mock_toggle.return_value = True
        mock_assign.return_value = True
        mock_labels.return_value = True

        conv_id = asyncio.run(chatwoot_service.ensure_main_account_bot_lock("+5534999991234"))

        # A conversa mais recente (110) deve ser mantida aberta
        assert conv_id == 110
        mock_toggle.assert_any_call(110, status="open", account_id=1)
        # As anteriores (105) que estavam abertas devem ser encerradas
        mock_toggle.assert_any_call(105, status="resolved", account_id=1)


def test_resolve_other_conversations_for_phone_encerra_duplicadas():
    from app.core.chatwoot_service import chatwoot_service

    with patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as mock_req, \
         patch.object(chatwoot_service, "toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch.object(chatwoot_service, "add_conversation_labels", new_callable=AsyncMock) as mock_labels:

        mock_req.side_effect = [
            # contacts/search na Conta 2 (Diretoria)
            {"payload": [{"id": 20, "phone_number": "+5534999991234"}]},
            # contacts/20/conversations na Conta 2 (Diretoria) com conversas 67 e 70
            {"payload": [
                {"id": 67, "status": "open"},
                {"id": 70, "status": "open"}
            ]}
        ]
        mock_toggle.return_value = True
        mock_labels.return_value = True

        # Ao manter a #67 aberta, a #70 deve ser encerrada
        fechadas = asyncio.run(chatwoot_service.resolve_other_conversations_for_phone(
            phone_number="+5534999991234",
            keep_conversation_id=67,
            account_id=2
        ))

        assert fechadas == 1
        mock_toggle.assert_called_once_with(70, status="resolved", account_id=2)
        mock_labels.assert_called_once_with(70, [], account_id=2)


def test_relay_service_dedup_mensagem_repetida():
    relay_service._processed_relayed_messages.clear()
    payload = {
        "id": 9991,
        "event": "message_created",
        "message_type": "incoming",
        "content": "Foto do comprovante",
        "account": {"id": 1},
        "sender": {"id": 99, "type": "Contact", "name": "Cliente Dedup", "phone_number": "+5534999991234"},
        "conversation": {
            "id": 100,
            "account_id": 1,
            "status": "open",
            "labels": []
        },
        "attachments": [{"data_url": "https://chat.janiopontes.com.br/rails/active_storage/foto.png"}]
    }

    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", new_callable=AsyncMock) as mock_find, \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.garantir_conversa_aberta", new_callable=AsyncMock) as mock_open:

        mock_req.return_value = []
        async def side_effect_find(phone, acc_id, *args, **kwargs):
            if acc_id == 5:
                return 705
            return None

        mock_find.side_effect = side_effect_find
        mock_inject.return_value = True
        mock_open.return_value = True

        # Primeira execução: processa e injeta
        sucesso1 = asyncio.run(relay_service.processar_mensagem_incoming(payload))
        assert sucesso1 is True
        assert mock_inject.call_count == 1

        # Segunda execução com mesmo message_id (ex: message_updated repetido): deduplica sem re-injetar
        sucesso2 = asyncio.run(relay_service.processar_mensagem_incoming(payload))
        assert sucesso2 is True
        assert mock_inject.call_count == 1  # Mantém 1, não injetou de novo!


def test_webhook_processa_message_updated_incoming():
    from app.routers.webhook import processar_evento_chatwoot

    payload = {
        "id": 9992,
        "event": "message_updated",
        "message_type": "incoming",
        "content": "Documento atualizado",
        "account": {"id": 1},
        "sender": {"id": 99, "type": "Contact", "name": "Cliente Update", "phone_number": "+5534999991234"},
        "conversation": {
            "id": 100,
            "account_id": 1,
            "status": "open",
            "labels": []
        },
        "attachments": [{"data_url": "https://chat.janiopontes.com.br/rails/active_storage/doc.pdf"}]
    }

    with patch("app.services.central_atendimento.relay_service.relay_service.processar_mensagem_incoming", new_callable=AsyncMock) as mock_incoming:
        mock_incoming.return_value = True

        asyncio.run(processar_evento_chatwoot(payload))
        mock_incoming.assert_called_once_with(payload)



