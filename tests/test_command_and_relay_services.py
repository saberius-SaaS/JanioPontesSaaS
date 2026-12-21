import asyncio
import pytest
from unittest.mock import AsyncMock, patch

from app.core.config import settings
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

        async def fake_req(method, endpoint, data=None, account_id=None):
            if "contacts/search" in endpoint:
                return {"payload": [{"id": 20, "phone_number": "+5534999991234"}]}
            elif "contacts/20/conversations" in endpoint:
                return {"payload": [
                    {"id": 67, "status": "open"},
                    {"id": 70, "status": "open"}
                ]}
            return {}

        mock_req.side_effect = fake_req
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


def test_find_conversation_by_phone_suporta_variantes_9_digito_e_fixo():
    """
    Garante que find_conversation_by_phone não interrompe a busca na primeira variante
    quando existem contatos duplicados (ex: fixo sem 9 e histórico antigo com 9).
    """
    from app.core.chatwoot_service import chatwoot_service

    # Simular:
    # 1ª busca (5534935220822): acha contato #1008, mas contato #1008 só tem conversa resolved (#85).
    # 2ª busca (34935220822): acha contato #1008.
    # 3ª busca (3435220822): acha contato #2024, e contato #2024 tem conversa open (#126).
    async def fake_request(method, endpoint, data=None, account_id=None):
        if "contacts/search?q=" in endpoint:
            if "935220822" in endpoint:
                return [{"id": 1008, "phone_number": "+5534935220822"}]
            elif "35220822" in endpoint:
                return [{"id": 2024, "phone_number": "+553435220822"}]
            return []
        elif "contacts/1008/conversations" in endpoint:
            return [{"id": 85, "status": "resolved"}]
        elif "contacts/2024/conversations" in endpoint:
            return [{"id": 126, "status": "open"}]
        return []

    with patch.object(chatwoot_service, "_request", side_effect=fake_request):
        conv_id = asyncio.run(chatwoot_service.find_conversation_by_phone("+5534935220822", account_id=2, only_open=True))
        assert conv_id == 126

        conv_id_fixo = asyncio.run(chatwoot_service.find_conversation_by_phone("+553435220822", account_id=2, only_open=True))
        assert conv_id_fixo == 126


def test_resolve_other_conversations_for_phone_encerra_mesmo_com_atividade_recente():
    """Garante que conversas duplicadas recentes (< 120s) sejam encerradas sem serem ignoradas."""
    from app.core.chatwoot_service import chatwoot_service
    import time

    with patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as mock_req, \
         patch.object(chatwoot_service, "toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch.object(chatwoot_service, "add_conversation_labels", new_callable=AsyncMock) as mock_labels:

        agora = int(time.time())
        async def fake_req(method, endpoint, data=None, account_id=None):
            if "contacts/search" in endpoint:
                return {"payload": [{"id": 30, "phone_number": "+5534988173434"}]}
            elif "contacts/30/conversations" in endpoint:
                return {"payload": [
                    {"id": 86, "status": "open", "last_activity_at": agora},
                    {"id": 77, "status": "open", "last_activity_at": agora - 5}
                ]}
            return {}

        mock_req.side_effect = fake_req
        mock_toggle.return_value = True
        mock_labels.return_value = True

        fechadas = asyncio.run(chatwoot_service.resolve_other_conversations_for_phone(
            phone_number="+5534988173434",
            keep_conversation_id=86,
            account_id=3
        ))

        assert fechadas == 1
        mock_toggle.assert_called_once_with(77, status="resolved", account_id=3)
        mock_labels.assert_called_once_with(77, [], account_id=3)


def test_relay_service_atendimento_recente_resolvido_nao_reabre_conversa_antiga():
    """Garante que ao encaminhar mensagem para depto com conversa recente RESOLVIDA (<24h), a antiga não é reaberta."""
    payload = {
        "id": 9995,
        "event": "message_created",
        "message_type": "incoming",
        "content": "Preciso falar com o societário",
        "account": {"id": 1},
        "sender": {"id": 1065, "type": "Contact", "name": "Impertec Uberaba", "phone_number": "+5534988173434"},
        "conversation": {
            "id": 712,
            "account_id": 1,
            "status": "open",
            "labels": []
        }
    }

    with patch.object(settings, "AI_TRIAGE_ENABLED", False), \
         patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", new_callable=AsyncMock) as mock_find_open, \
         patch("app.core.chatwoot_service.chatwoot_service.find_latest_conversation_by_phone", new_callable=AsyncMock) as mock_find_latest, \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.garantir_conversa_aberta", new_callable=AsyncMock) as mock_open, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock) as mock_lock:

        mock_req.return_value = []
        mock_find_open.return_value = None  # Nenhuma conversa aberta
        # Retorna conversa #77 recente mas com status RESOLVED na Conta 3
        async def side_effect_latest(phone, acc_id, *args, **kwargs):
            if acc_id == 3:
                return {
                    "id": 77,
                    "status": "resolved",
                    "activity_time": 1000,
                    "is_recent": True
                }
            return None

        mock_find_latest.side_effect = side_effect_latest
        mock_inject.return_value = True
        mock_open.return_value = True
        mock_lock.return_value = True

        sucesso = asyncio.run(relay_service.processar_mensagem_incoming(payload))

        assert sucesso is True
        mock_inject.assert_called_once()
        # Não deve tentar forçar a reabertura da conversa antiga #77
        mock_open.assert_not_called()
        # Mas deve travar o bot na Conta 1
        mock_lock.assert_called_once_with("+5534988173434")


def test_relay_service_admin_reset_comando_limpa_cache_e_conversa(monkeypatch):
    """Valida que o envio de #reset por um Administrador no WhatsApp limpa o cache e resolve as conversas."""
    from unittest.mock import patch, AsyncMock
    import asyncio
    from app.services.central_atendimento.relay_service import relay_service
    from app.core.chatwoot_service import chatwoot_service
    from app.core.config import settings

    monkeypatch.setattr(settings, "AI_TRIAGE_ENABLED", True)
    monkeypatch.setattr(settings, "AI_TRIAGE_ADMIN_PHONES", ["+5534999721001"], raising=False)

    payload = {
        "id": 9998,
        "event": "message_created",
        "message_type": "incoming",
        "content": "#reset",
        "account": {"id": 1},
        "sender": {"id": 1001, "type": "Contact", "name": "Janio Pontes", "phone_number": "+5534999721001"},
        "conversation": {
            "id": 888,
            "account_id": 1,
            "status": "open",
            "labels": []
        }
    }

    with patch.object(chatwoot_service, "limpar_ativo_departamento") as mock_clear, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock) as mock_travar, \
         patch.object(chatwoot_service, "resolve_other_conversations_for_phone", new_callable=AsyncMock) as mock_resolve_others, \
         patch.object(chatwoot_service, "send_message_with_attachments", new_callable=AsyncMock) as mock_send:

        mock_travar.return_value = 888
        mock_resolve_others.return_value = 1
        mock_send.return_value = {"id": 5555}

        sucesso = asyncio.run(relay_service.processar_mensagem_incoming(payload))

        assert sucesso is True
        mock_clear.assert_called_once_with("+5534999721001")
        mock_travar.assert_called_once_with("+5534999721001")
        mock_send.assert_called_once()
        sent_content = mock_send.call_args[1]["content"]
        assert "Ambiente de Testes Resetado" in sent_content


def test_relay_service_nao_dispara_despedida_se_atendente_humano_atribuido():
    """Garante que se uma conversa setorial possuir um atendente humano atribuído, o robô NÃO envia despedida cordial."""
    from unittest.mock import patch, AsyncMock
    import asyncio
    from app.services.central_atendimento.relay_service import relay_service
    from app.core.chatwoot_service import chatwoot_service
    from app.core.config import settings

    payload = {
        "id": 9999,
        "event": "message_created",
        "message_type": "incoming",
        "content": "Muito obrigado!",
        "account": {"id": 1},
        "sender": {"id": 200, "type": "Contact", "name": "Tiago Cliente", "phone_number": "+553491166393"},
        "conversation": {
            "id": 751,
            "account_id": 1,
            "status": "open",
            "labels": []
        }
    }

    with patch.object(settings, "AI_TRIAGE_ENABLED", True), \
         patch.object(chatwoot_service, "obter_ativo_departamento") as mock_cache, \
         patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as mock_req, \
         patch.object(chatwoot_service, "inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.garantir_conversa_aberta", new_callable=AsyncMock) as mock_open, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock) as mock_lock, \
         patch.object(chatwoot_service, "send_message_with_attachments", new_callable=AsyncMock) as mock_send:

        # Atendimento ativo no Societário (Conta 3, conversa 340)
        mock_cache.return_value = {"account_id": 3, "conversation_id": 340}

        # Conversa atribuída à atendente humana 'Alriane'
        mock_req.return_value = {
            "payload": {
                "id": 340,
                "status": "open",
                "meta": {
                    "assignee": {
                        "id": 10,
                        "name": "Alriane",
                        "email": "cadastro@janiopontes.com.br"
                    }
                }
            }
        }
        mock_inject.return_value = True
        mock_open.return_value = True
        mock_lock.return_value = True

        sucesso = asyncio.run(relay_service.processar_mensagem_incoming(payload))

        assert sucesso is True
        mock_inject.assert_called_once()
        # O robô NUNCA deve enviar despedida para o cliente pois Alriane está atribuída
        mock_send.assert_not_called()
