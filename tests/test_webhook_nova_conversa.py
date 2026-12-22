import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from app.core.config import settings

def test_webhook_nova_conversa_outgoing_aplica_etiquetas(client):
    """
    Testa se ao enviar mensagem outgoing/template, as etiquetas proativo/sistema são aplicadas.
    """
    payload = {
        "event": "message_created",
        "message_type": "template",
        "content": "Olá, digite OK para aceitar",
        "account": {"id": 1},
        "sender": {"id": 10, "type": "User", "name": "Atendente Teste"},
        "conversation": {
            "id": 500,
            "account_id": 1,
            "assignee_id": 10,
            "labels": []
        }
    }

    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch("app.core.chatwoot_service.chatwoot_service.assign_to_agent_id", new_callable=AsyncMock) as mock_assign_id, \
         patch("app.core.chatwoot_service.chatwoot_service.assign_to_default_agent", new_callable=AsyncMock) as mock_assign_def, \
         patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock) as mock_labels:

        mock_req.return_value = []
        mock_toggle.return_value = True
        mock_assign_id.return_value = True
        mock_assign_def.return_value = True
        mock_labels.return_value = True

        res = client.post("/webhook/chatwoot", json=payload)
        assert res.status_code == 200
        assert res.json()["status"] == "success"
        mock_labels.assert_called_with(500, ["sistema", "proativo"], account_id=1)
        mock_toggle.assert_called_with(500, status="open", account_id=1)


def test_webhook_outgoing_mensagem_encerramento_ignora_reabertura(client):
    """
    Testa se ao enviar a mensagem padrão de encerramento, o webhook NÃO tenta reabrir a conversa.
    """
    payload = {
        "event": "message_created",
        "message_type": "outgoing",
        "content": "Seu atendimento foi concluído! Agradecemos o contato.",
        "account": {"id": 2},
        "sender": {"id": 10, "type": "User", "name": "Atendente Teste"},
        "conversation": {
            "id": 500,
            "account_id": 2,
            "status": "resolved",
            "labels": []
        }
    }

    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.garantir_conversa_aberta", new_callable=AsyncMock) as mock_garantir:

        mock_req.return_value = []
        mock_toggle.return_value = True

        res = client.post("/webhook/chatwoot", json=payload)
        assert res.status_code == 200
        assert res.json()["status"] == "success"
        assert not mock_garantir.called
        assert not mock_toggle.called


def test_webhook_cliente_responde_ok_proativo(client):
    """
    Testa quando o cliente responde 'OK' a uma mensagem proativa.
    Deve abrir a conversa (status=open), atribuir agente e ignorar Typebot.
    """
    payload = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "OK",
        "account": {"id": 1},
        "sender": {"id": 99, "type": "Contact", "name": "Cliente Teste", "phone_number": "+5534999721001"},
        "conversation": {
            "id": 501,
            "account_id": 1,
            "labels": ["proativo", "sistema"]
        }
    }

    with patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch("app.core.chatwoot_service.chatwoot_service.assign_to_default_agent", new_callable=AsyncMock) as mock_assign, \
         patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req:

        mock_toggle.return_value = True
        mock_assign.return_value = True
        mock_req.return_value = []

        res = client.post("/webhook/chatwoot", json=payload)
        assert res.status_code == 200
        assert res.json()["status"] == "success"

        mock_toggle.assert_called_with(501, status="open", account_id=1)


def test_webhook_cliente_responde_ok_sem_etiqueta_mas_historico_proativo(client):
    """
    Testa cliente digitando 'OK' em conversa sem etiqueta prévia, mas com histórico de mensagem enviada por atendente.
    """
    payload = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "OK",
        "account": {"id": 1},
        "sender": {"id": 99, "type": "Contact", "name": "Cliente Teste", "phone_number": "+5534999721001"},
        "conversation": {
            "id": 502,
            "account_id": 1,
            "labels": []
        }
    }

    mock_history = [
        {"id": 1, "content": "Olá, digite OK", "message_type": "template", "sender": {"type": "User"}}
    ]

    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock) as mock_hist, \
         patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch("app.core.chatwoot_service.chatwoot_service.assign_to_default_agent", new_callable=AsyncMock) as mock_assign, \
         patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock) as mock_labels:

        mock_req.return_value = []
        mock_hist.return_value = mock_history
        mock_toggle.return_value = True
        mock_assign.return_value = True
        mock_labels.return_value = True

        res = client.post("/webhook/chatwoot", json=payload)
        assert res.status_code == 200

        mock_toggle.assert_called_with(502, status="open", account_id=1)
        mock_labels.assert_called_with(502, ["sistema", "proativo"], account_id=1)


def test_webhook_conversa_reaberta_status_open_bloqueia_typebot(client):
    """
    Testa conversa reaberta (status='open') sem etiquetas previas.
    Deve ignorar o Typebot, reaplicar etiquetas proativo/sistema e manter a conversa aberta.
    """
    payload = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "Olá, preciso tirar uma duvida",
        "account": {"id": 1},
        "sender": {"id": 99, "type": "Contact", "name": "Cliente Padrao", "phone_number": "+5534999998888"},
        "conversation": {
            "id": 503,
            "account_id": 1,
            "status": "open",
            "labels": []
        }
    }

    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch("app.core.chatwoot_service.chatwoot_service.assign_to_default_agent", new_callable=AsyncMock) as mock_assign, \
         patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock) as mock_labels:

        mock_req.return_value = []
        mock_toggle.return_value = True
        mock_assign.return_value = True
        mock_labels.return_value = True

        res = client.post("/webhook/chatwoot", json=payload)
        assert res.status_code == 200
        assert res.json()["status"] == "success"

        mock_toggle.assert_called_with(503, status="open", account_id=1)
        mock_labels.assert_called_with(503, ["sistema", "proativo"], account_id=1)


def test_webhook_encaminhamento_departamento_mantem_conta1_aberta_e_proativa(client):
    """
    Testa mensagem chegando na Conta 1 para um cliente que possui atendimento em departamento (ex: Conta 4).
    O webhook deve encaminhar para o departamento e MANTER a Conta 1 aberta com proativo/sistema (nunca resolved),
    garantindo que o Typebot não intercepte respostas futuras.
    """
    payload = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "Segue o documento solicitado",
        "account": {"id": 1},
        "sender": {"id": 99, "type": "Contact", "name": "Cliente Fiscal", "phone_number": "+5534999721001"},
        "conversation": {
            "id": 601,
            "account_id": 1,
            "status": "open",
            "labels": []
        }
    }

    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", new_callable=AsyncMock) as mock_find, \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
         patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch("app.core.chatwoot_service.chatwoot_service.assign_to_default_agent", new_callable=AsyncMock) as mock_assign, \
         patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock) as mock_labels:

        async def mock_req_handler(method, endpoint, *args, **kwargs):
            if "contacts/search" in endpoint:
                return {"payload": [{"id": 10, "phone_number": "+5534999721001"}]}
            if "contacts/10/conversations" in endpoint:
                return {"payload": [{"id": 601, "inbox_id": 1, "status": "open"}]}
            if "conversations/777" in endpoint:
                return {"payload": {"id": 777, "meta": {"sender": {"phone_number": "+5534999721001"}}}}
            return {"payload": []}

        mock_req.side_effect = mock_req_handler
        # Simula que encontrou a conversa #777 na Conta 4 (Pessoal)
        async def side_effect_find(phone, acc_id, *args, **kwargs):
            if acc_id == 4:
                return 777
            return None

        mock_find.side_effect = side_effect_find
        mock_inject.return_value = True
        mock_toggle.return_value = True
        mock_assign.return_value = True
        mock_labels.return_value = True

        res = client.post("/webhook/chatwoot", json=payload)
        assert res.status_code == 200
        assert res.json()["status"] == "success"

        # Injetou no inbox do depto
        mock_inject.assert_called_once()

        # Garantiu status open na conversa do departamento (Conta 4)
        mock_toggle.assert_any_call(777, status="open", account_id=4)

        # Garantiu status open na Conta 1 (Principal) para travar o Typebot
        mock_toggle.assert_any_call(601, status="open", account_id=1)

        # Aplicou etiquetas de controle na Conta 1
        mock_labels.assert_any_call(601, ["sistema", "proativo"], account_id=1)


def test_webhook_auto_reopen_atendimento_recente(client):
    """
    Testa se uma mensagem na Conta 1 para um contato cuja conversa no setor foi encerrada
    há menos de 24 horas dispara a auto-reabertura no departamento correto e entrega a mensagem.
    """
    import time
    from app.core.chatwoot_service import chatwoot_service
    from app.services.central_atendimento.relay_service import relay_service
    chatwoot_service._phone_active_dept_cache.clear()
    relay_service._processed_relayed_messages.clear()

    payload = {
        "event": "message_created",
        "id": 88812,
        "message_type": "incoming",
        "content": "Olá, ainda tenho uma dúvida sobre o contrato",
        "account": {"id": 1},
        "sender": {
            "id": 20,
            "type": "Contact",
            "name": "Cliente Antigo",
            "phone_number": "+5534999729999"
        },
        "conversation": {
            "id": 1050,
            "account_id": 1,
            "status": "pending",
            "labels": []
        }
    }

    with patch.object(settings, "AI_TRIAGE_ENABLED", False), \
         patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", new_callable=AsyncMock) as mock_find_open, \
         patch("app.core.chatwoot_service.chatwoot_service.find_latest_conversation_by_phone", new_callable=AsyncMock) as mock_find_latest, \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
         patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch("app.core.chatwoot_service.chatwoot_service.assign_to_default_agent", new_callable=AsyncMock) as mock_assign, \
         patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock) as mock_labels:

        async def mock_req_handler(method, endpoint, *args, **kwargs):
            if "contacts/search" in endpoint:
                return {"payload": [{"id": 20, "phone_number": "+5534999729999"}]}
            if "contacts/20/conversations" in endpoint:
                return {"payload": [{"id": 1050, "inbox_id": 1, "status": "open"}]}
            if "conversations/888" in endpoint:
                return {"payload": {"id": 888, "meta": {"sender": {"phone_number": "+5534999729999"}}}}
            return {"payload": []}

        mock_req.side_effect = mock_req_handler
        mock_find_open.return_value = None  # Nenhuma aberta

        # Retorna conversa recente encerrada há 2 horas na Conta 3 (Societário)
        async def side_effect_latest(phone, acc_id, max_age_seconds=86400):
            if acc_id == 3:
                return {
                    "id": 888,
                    "status": "resolved",
                    "activity_time": int(time.time()) - 7200,
                    "is_open": False,
                    "is_recent": True
                }
            return None

        mock_find_latest.side_effect = side_effect_latest
        mock_inject.return_value = True
        mock_toggle.return_value = True
        mock_assign.return_value = True
        mock_labels.return_value = True

        res = client.post("/webhook/chatwoot", json=payload)
        # Injetou no inbox do depto societário (Conta 3) para criar a nova conversa nativa com a mensagem
        mock_inject.assert_called_once()
        assert "+5534999729999" in mock_inject.call_args.kwargs.get("customer_phone", "")

        # Garante que a conversa antiga resolvida #888 NÃO foi reaberta para não criar duplicata fantasma no painel
        for call_item in mock_toggle.call_args_list:
            args, kwargs = call_item
            if args and args[0] == 888:
                assert kwargs.get("status") != "open", "Conversa antiga resolvida não deve ser forçada para open"



def test_sync_status_e_sincronizacao_contextual(client):
    """
    Testa os novos endpoints /sync-status e /sincronizar.
    """
    from app.models.usuario import Usuario
    mock_user = Usuario(id=1, nome="Admin Teste", nivel="ADMIN", email="admin@teste.com")

    with patch("app.routers.central_atendimento.conversations._obter_usuario_atual", return_value=mock_user), \
         patch("app.routers.central_atendimento.conversations._validar_permissao_conta", return_value=True), \
         patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock) as mock_msgs, \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", new_callable=AsyncMock) as mock_find, \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
         patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch("app.core.chatwoot_service.chatwoot_service.assign_to_default_agent", new_callable=AsyncMock) as mock_assign, \
         patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock) as mock_labels:

        # 1. Simula detalhes da conversa setorial (Conta 3, Conversa 888)
        async def mock_req_handler(method, endpoint, *args, **kwargs):
            if "conversations/888" in endpoint:
                return {
                    "payload": {
                        "id": 888,
                        "account_id": 3,
                        "status": "open",
                        "meta": {"sender": {"phone_number": "+5534999729999", "name": "Cliente Teste"}}
                    }
                }
            if "contacts/search" in endpoint:
                return {"payload": [{"id": 20, "phone_number": "+5534999729999"}]}
            if "contacts/20/conversations" in endpoint:
                return {"payload": [{"id": 1050, "inbox_id": 1, "status": "open"}]}
            return {"payload": []}

        mock_req.side_effect = mock_req_handler

        # Mensagens no setor: não tem a mensagem "preciso de ajuda urgente"
        import time
        agora = int(time.time())
        async def side_effect_msgs(conv_id, account_id):
            if account_id == 3:
                return [{"id": 1, "message_type": "outgoing", "content": "Olá!", "private": False}]
            if account_id == 1:
                return [
                    {"id": 2, "message_type": "incoming", "content": "preciso de ajuda urgente", "private": False, "created_at": agora - 60}
                ]
            return []

        mock_msgs.side_effect = side_effect_msgs
        mock_find.return_value = 1050
        mock_inject.return_value = True
        mock_toggle.return_value = True
        mock_assign.return_value = True
        mock_labels.return_value = True

        # Teste 1: GET sync-status
        res_status = client.get("/api/central/conversas/3/888/sync-status")
        assert res_status.status_code == 200
        data_status = res_status.json()
        assert data_status["desincronizado"] is True
        assert data_status["missing_count"] == 1
        assert "preciso de ajuda urgente" in data_status["missing_messages"][0]["content"]

        # Teste 2: POST sincronizar
        res_sync = client.post("/api/central/conversas/3/888/sincronizar")
        assert res_sync.status_code == 200
        data_sync = res_sync.json()
        assert data_sync["status"] == "success"
        assert data_sync["injected_count"] == 1

        # Garante injeção com prefixo de data/hora original
        mock_inject.assert_called_once()
        injected_content = mock_inject.call_args.kwargs.get("content", "")
        assert "🕒 [Enviada pelo cliente em" in injected_content
        assert "preciso de ajuda urgente" in injected_content


def test_webhook_ignora_escolha_menu_triagem_com_acento(client):
    """
    Testa se mensagens que representam escolhas de menu de triagem com ou sem acento
    (ex: 'Depto Societário', 'Depto Contábil', '1') são ignoradas pelo relay_service
    para que o Typebot faça o roteamento nativamente sem interferência.
    """
    payload = {
        "event": "message_created",
        "id": 99999,
        "message_type": "incoming",
        "content": "Depto Societário",
        "account": {"id": 1},
        "sender": {
            "id": 50,
            "type": "Contact",
            "name": "Janio Pontes",
            "phone_number": "+5534999721001"
        },
        "conversation": {
            "id": 650,
            "account_id": 1,
            "status": "bot",
            "labels": []
        }
    }

    with patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
         patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle:

        res = client.post("/webhook/chatwoot", json=payload)
        assert res.status_code == 200
        assert res.json()["status"] == "success"

        # NÃO deve injetar em outro departamento
        mock_inject.assert_not_called()
        # NÃO deve alterar status da conversa Conta 1
        mock_toggle.assert_not_called()




