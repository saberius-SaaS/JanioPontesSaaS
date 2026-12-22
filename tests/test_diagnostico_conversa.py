import pytest
from unittest.mock import patch, AsyncMock
from app.models.usuario import Usuario
from app.models.base import gerar_uuid

admin_user = Usuario(
    id=gerar_uuid(),
    email="admin_diag@saas.com",
    nome="Admin Diagnostico",
    nivel="ADMIN",
    ativo=True
)

common_user = Usuario(
    id=gerar_uuid(),
    email="user_diag@saas.com",
    nome="User Comum",
    nivel="USER",
    ativo=True
)


@patch("app.routers.central_atendimento.conversations._obter_usuario_atual")
def test_diagnostico_conversa_permissao_negada_para_usuario_comum(mock_user, client):
    """Garante que usuários que não sejam ADMIN/MASTER recebam 403 Forbidden."""
    mock_user.return_value = common_user
    response = client.get("/api/central/conversas/2/90/diagnostico")
    assert response.status_code == 403


@patch("app.routers.central_atendimento.conversations._obter_usuario_atual")
def test_diagnostico_conversa_detecta_mensagem_retida_na_conta_1(mock_user, client):
    """
    Simula o caso real:
    - Conta 2 (Diretoria) tem a conversa #90 com envio de template.
    - Conta 1 (Principal) recebeu 'OK' do cliente via WhatsApp.
    - O diagnóstico deve detectar 'desincronizado' e listar o 'OK' retido.
    """
    mock_user.return_value = admin_user

    sector_conv_payload = {
        "id": 90,
        "account_id": 2,
        "status": "open",
        "can_reply": False,
        "labels": ["sistema", "proativo"],
        "meta": {
            "sender": {
                "id": 101,
                "name": "Cliente VIP",
                "phone_number": "+5534999998888"
            }
        }
    }

    main_conv_payload = {
        "id": 507,
        "account_id": 1,
        "status": "open",
        "can_reply": True,
        "labels": ["sistema", "proativo"]
    }

    import time
    agora = int(time.time())
    sector_messages = [
        {
            "id": 1001,
            "message_type": 1,
            "private": False,
            "content": "[WhatsApp Enviado] Olá, confirmamos seu atendimento?",
            "created_at": agora - 120
        }
    ]

    main_messages = [
        {
            "id": 2001,
            "message_type": 0,
            "private": False,
            "content": "OK",
            "created_at": agora - 60
        }
    ]

    async def mock_request(method, endpoint, account_id=None, **kwargs):
        if endpoint == "conversations/90" and account_id == 2:
            return {"payload": sector_conv_payload}
        elif endpoint == "conversations/507" and account_id == 1:
            return {"payload": main_conv_payload}
        return {"payload": []}

    async def mock_get_messages(conversation_id, account_id=None):
        if conversation_id == 90 and account_id == 2:
            return sector_messages
        elif conversation_id == 507 and account_id == 1:
            return main_messages
        return []

    async def mock_find_conv(phone, acc_id, only_open=False):
        if acc_id == 1:
            return 507
        return None

    with patch("app.core.chatwoot_service.chatwoot_service._request", side_effect=mock_request), \
         patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", side_effect=mock_get_messages), \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", side_effect=mock_find_conv):

        response = client.get("/api/central/conversas/2/90/diagnostico")
        assert response.status_code == 200
        data = response.json()

        assert data["status"] == "success"
        assert data["conversation_id"] == 90
        assert data["account_id"] == 2
        assert data["client_phone"] == "+5534999998888"
        assert data["main_conversation"]["id"] == 507

        diag = data["diagnostico"]
        assert diag["state"] == "desincronizado"
        assert diag["missing_messages_count"] == 1
        assert diag["missing_messages"][0]["content"] == "OK"
        assert diag["can_recover"] is True


@patch("app.routers.central_atendimento.conversations._obter_usuario_atual")
def test_recuperar_conversa_injeta_e_reabre_janela(mock_user, client):
    """
    Testa a Ação Corretiva:
    - Identifica a mensagem 'OK' retida na Conta 1.
    - Chama inject_incoming_whatsapp_message na conta do setor (+5534331862192).
    - Reabre conversa e grava nota privada de auditoria.
    """
    mock_user.return_value = admin_user

    sector_conv_payload = {
        "id": 90,
        "account_id": 2,
        "status": "open",
        "can_reply": False,
        "labels": ["sistema", "proativo"],
        "meta": {
            "sender": {
                "id": 101,
                "name": "Cliente VIP",
                "phone_number": "+5534999998888"
            }
        }
    }

    async def mock_request(method, endpoint, account_id=None, **kwargs):
        if endpoint == "conversations/90" and account_id == 2:
            return {"payload": sector_conv_payload}
        elif endpoint == "conversations/507" and account_id == 1:
            return {"payload": {"id": 507, "account_id": 1, "status": "open"}}
        return {"payload": []}

    async def mock_get_messages(conversation_id, account_id=None):
        if conversation_id == 90:
            return []
        elif conversation_id == 507:
            return [{"id": 2001, "message_type": 0, "private": False, "content": "OK", "created_at": 1791893600}]
        return []

    async def mock_find_conv(phone, acc_id, only_open=False):
        return 507 if acc_id == 1 else None

    mock_inject = AsyncMock(return_value={"id": 9999})
    mock_garantir = AsyncMock(return_value=True)
    mock_travar = AsyncMock(return_value=507)
    mock_send = AsyncMock(return_value={"id": 8888})

    with patch("app.core.chatwoot_service.chatwoot_service._request", side_effect=mock_request), \
         patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", side_effect=mock_get_messages), \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", side_effect=mock_find_conv), \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", mock_inject), \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.garantir_conversa_aberta", mock_garantir), \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.travar_bot_conta_principal", mock_travar), \
         patch("app.core.chatwoot_service.chatwoot_service.send_message_with_attachments", mock_send):

        response = client.post("/api/central/conversas/2/90/recuperar")
        assert response.status_code == 200
        data = response.json()

        assert data["status"] == "success"
        assert data["injected_count"] == 1
        assert mock_inject.called
        assert mock_garantir.called
        assert mock_send.called


@patch("app.routers.central_atendimento.conversations._obter_usuario_atual")
def test_sync_status_ignora_opcoes_de_triagem_e_mensagens_anteriores(mock_user, client):
    """
    Garante que mensagens de triagem do bot (ex: 'Depto Societário', '3', 'Olá')
    ou enviadas antes da abertura da conversa no setor NÃO gerem falso positivo de desincronização.
    """
    mock_user.return_value = admin_user

    sector_conv_payload = {
        "id": 90,
        "account_id": 2,
        "status": "open",
        "created_at": 1791893500,
        "meta": {"sender": {"id": 101, "name": "Cliente VIP", "phone_number": "+5534999998888"}}
    }

    # Mensagens na Conta 1 durante a triagem inicial (antes de 1791893500)
    main_messages = [
        {"id": 2001, "message_type": 0, "private": False, "content": "Olá, bom dia", "created_at": 1791893450},
        {"id": 2002, "message_type": 0, "private": False, "content": "Depto Societário", "created_at": 1791893480},
        {"id": 2003, "message_type": 0, "private": False, "content": "3. Depto Societário", "created_at": 1791893490},
    ]

    async def mock_request(method, endpoint, account_id=None, **kwargs):
        if endpoint == "conversations/90" and account_id == 2:
            return {"payload": sector_conv_payload}
        return {"payload": []}

    async def mock_get_messages(conversation_id, account_id=None):
        if conversation_id == 90 and account_id == 2:
            return [{"id": 1001, "message_type": 0, "content": "Atendimento transferido", "created_at": 1791893500}]
        elif conversation_id == 507 and account_id == 1:
            return main_messages
        return []

    async def mock_find_conv(phone, acc_id, only_open=False):
        return 507 if acc_id == 1 else None

    with patch("app.core.chatwoot_service.chatwoot_service._request", side_effect=mock_request), \
         patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", side_effect=mock_get_messages), \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", side_effect=mock_find_conv):

        # 1. Verifica sync-status: deve retornar 0 mensagens pendentes
        response = client.get("/api/central/conversas/2/90/sync-status")
        assert response.status_code == 200
        data = response.json()
        assert data["desincronizado"] is False
        assert data["missing_count"] == 0
        assert data["missing_messages"] == []

        # 2. Verifica sincronização direta: não deve injetar opções de menu
        response_sync = client.post("/api/central/conversas/2/90/sincronizar")
        assert response_sync.status_code == 200
        data_sync = response_sync.json()
        assert data_sync["status"] == "success"
        assert data_sync["injected_count"] == 0


@patch("app.routers.central_atendimento.conversations._obter_usuario_atual")
def test_sync_status_detecta_e_sincroniza_mensagem_real_posterior(mock_user, client):
    """
    Garante que mensagens REAIS enviadas pelo cliente DURANTE o atendimento (após abertura da conversa)
    que porventura fiquem retidas na Conta 1 sejam detectadas e sincronizadas com precisão.
    """
    mock_user.return_value = admin_user

    import time
    agora = int(time.time())
    sector_conv_payload = {
        "id": 90,
        "account_id": 2,
        "status": "open",
        "created_at": agora - 120,
        "meta": {"sender": {"id": 101, "name": "Cliente VIP", "phone_number": "+5534999998888"}}
    }

    # Conta 1 recebeu uma mensagem legítima após a conversa do setor ter sido criada
    main_messages = [
        {"id": 2001, "message_type": 0, "private": False, "content": "Depto Societário", "created_at": agora - 140},
        {"id": 2002, "message_type": 0, "private": False, "content": "Segue o contrato assinado em anexo", "created_at": agora - 60},
    ]

    async def mock_request(method, endpoint, account_id=None, **kwargs):
        if endpoint == "conversations/90" and account_id == 2:
            return {"payload": sector_conv_payload}
        return {"payload": []}

    async def mock_get_messages(conversation_id, account_id=None):
        if conversation_id == 90 and account_id == 2:
            return [{"id": 1001, "message_type": 0, "content": "Atendimento transferido", "created_at": agora - 120}]
        elif conversation_id == 507 and account_id == 1:
            return main_messages
        return []

    async def mock_find_conv(phone, acc_id, only_open=False):
        return 507 if acc_id == 1 else None

    mock_inject = AsyncMock(return_value={"id": 9999})
    mock_garantir = AsyncMock(return_value=True)
    mock_travar = AsyncMock(return_value=507)

    with patch("app.core.chatwoot_service.chatwoot_service._request", side_effect=mock_request), \
         patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", side_effect=mock_get_messages), \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", side_effect=mock_find_conv), \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", mock_inject), \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.garantir_conversa_aberta", mock_garantir), \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.travar_bot_conta_principal", mock_travar):

        # 1. Verifica sync-status: deve detectar apenas a mensagem real posterior
        response = client.get("/api/central/conversas/2/90/sync-status")
        assert response.status_code == 200
        data = response.json()
        assert data["desincronizado"] is True
        assert data["missing_count"] == 1
        assert data["missing_messages"][0]["content"] == "Segue o contrato assinado em anexo"

        # 2. Executa sincronização direta
        response_sync = client.post("/api/central/conversas/2/90/sincronizar")
        assert response_sync.status_code == 200
        data_sync = response_sync.json()
        assert data_sync["status"] == "success"
        assert data_sync["injected_count"] == 1
        assert mock_inject.called
        injected_content = mock_inject.call_args[1]["content"]
        assert "Segue o contrato assinado em anexo" in injected_content
        assert "Depto Societário" not in injected_content

