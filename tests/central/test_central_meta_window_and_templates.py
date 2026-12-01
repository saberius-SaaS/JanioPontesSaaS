import asyncio
import time
from unittest.mock import AsyncMock, patch

from app.models.usuario import Usuario


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.send_template_notification", new_callable=AsyncMock)
@patch("app.services.central_atendimento.lifecycle.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock)
def test_enviar_template_conversa_existente(
    mock_labels,
    mock_toggle,
    mock_travar,
    mock_send_template,
    mock_req,
    mock_perm,
    mock_user,
    client,
):
    """Garante o disparo de template oficial com preenchimento de parâmetros para conversa existente fora da janela 24h."""
    mock_send_template.return_value = True
    mock_req.return_value = {
        "id": 101,
        "inbox_id": 1,
        "meta": {
            "sender": {
                "id": 55,
                "name": "João da Silva",
                "phone_number": "+5534999998888",
            }
        },
    }

    payload = {
        "template_name": "primeiro_contato",
        "template_params": ["João"],
    }

    response = client.post("/api/central/conversas/1/101/enviar-template", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "primeiro_contato" in data["message"]


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.send_template_notification", new_callable=AsyncMock)
@patch("app.services.central_atendimento.lifecycle.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock)
def test_enviar_template_conversa_subconta_diretoria(
    mock_labels,
    mock_toggle,
    mock_travar,
    mock_send_template,
    mock_req,
    mock_perm,
    mock_user,
    client,
):
    """Garante o disparo de template oficial para conversas na Conta 2 (Diretoria) com busca resiliente de telefone."""
    mock_send_template.return_value = True
    mock_req.return_value = {
        "id": 77,
        "inbox_id": 13,
        "meta": {
            "sender": {
                "id": 88,
                "name": "Cliente Diretoria",
                "phone_number": "+5534988887777",
            }
        },
    }

    payload = {
        "template_name": "primeiro_contato",
        "template_params": ["Diretoria"],
    }

    response = client.post("/api/central/conversas/2/77/enviar-template", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["phone"] == "+5534988887777"
    assert mock_send_template.called
    assert mock_travar.called


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.mark_conversation_as_read", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
def test_validar_janela_meta_expirada_com_erro_reengajamento(
    mock_get_msgs,
    mock_mark_read,
    mock_val_perm,
    mock_user,
    client,
):
    """Garante que o backend identifica can_reply: False quando há erro de reengajamento Meta (131047)."""
    mock_user.return_value = Usuario(id="admin-uuid", nome="Atendente Silva", email="silva@empresa.com", nivel="ADMIN", ativo=True)
    mock_mark_read.return_value = True

    # Mensagem enviada com status failed e erro 131047
    mock_get_msgs.return_value = [
        {
            "id": 4725,
            "content": "Tudo bem?",
            "message_type": 1,
            "status": "failed",
            "content_attributes": {"external_error": "131047: Re-engagement message"},
            "created_at": 1791377493,
            "sender": {"id": 12, "name": "Sistema SaaS"},
        }
    ]

    response = client.get("/api/central/conversas/2/77/mensagens")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["can_reply"] is False
    assert len(data["payload"]) == 1


def test_chatwoot_service_whatsapp_credentials_fallback():
    """Garante que o ChatwootService faz fallback para a Conta 1 quando a subconta não tem credenciais Meta diretas."""
    from app.core.chatwoot_service import ChatwootService

    svc = ChatwootService()
    svc._cached_whatsapp_creds = None

    async def fake_req(method, endpoint, data=None, account_id=None):
        if account_id == 2:
            # Conta 2 tem apenas inbox API sem provider_config
            return [{"id": 13, "channel_type": "Channel::Api", "provider_config": {}}]
        elif account_id == 1:
            # Conta 1 tem inbox WhatsApp Cloud com credenciais
            return [
                {
                    "id": 1,
                    "channel_type": "Channel::Whatsapp",
                    "provider_config": {
                        "phone_number_id": "1234567890",
                        "api_key": "meta_fake_token_abc",
                    },
                }
            ]
        return []

    with patch.object(svc, "_request", new_callable=AsyncMock) as mock_r:
        mock_r.side_effect = fake_req
        creds = asyncio.run(svc._get_whatsapp_credentials(inbox_id=13, account_id=2))
        assert creds is not None
        assert creds["phone_number_id"] == "1234567890"
        assert creds["api_key"] == "meta_fake_token_abc"


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.mark_conversation_as_read", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
def test_janela_meta_fechada_quando_apenas_template_enviado_sem_resposta_cliente(
    mock_get_msgs,
    mock_mark_read,
    mock_val_perm,
    mock_user,
    client,
):
    """Garante que conversas com apenas templates enviados (cliente ainda não respondeu OK) mantêm can_reply=False."""
    mock_user.return_value = Usuario(id="admin-uuid", nome="Atendente", email="atendente@empresa.com", nivel="ADMIN", ativo=True)
    mock_mark_read.return_value = True

    # Mensagem de log de template Meta enviada pelo sistema/atendente
    mock_get_msgs.return_value = [
        {
            "id": 1050,
            "content": "📱 [WhatsApp Enviado]\nTemplate: ola_digite_ok\nParâmetros: Cliente",
            "message_type": "outgoing",
            "private": True,
            "content_attributes": {"is_template_log": True, "sender_name": "Atendente"},
            "created_at": int(time.time()),
            "sender": {"id": 12, "name": "Atendente", "type": "user"},
        }
    ]

    response = client.get("/api/central/conversas/5/15/mensagens")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["can_reply"] is False


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.send_message_with_attachments", new_callable=AsyncMock)
def test_bloqueio_envio_mensagem_comum_quando_janela_meta_fechada(
    mock_send,
    mock_get_msgs,
    mock_val_perm,
    mock_user,
    client,
):
    """Garante que tentar enviar mensagem pública quando o cliente ainda não abriu a janela resulta em erro 400."""
    mock_user.return_value = Usuario(id="admin-uuid", nome="Atendente", email="atendente@empresa.com", nivel="ADMIN", ativo=True)

    # Conversa onde só existe o template enviado e o cliente não respondeu
    mock_get_msgs.return_value = [
        {
            "id": 1050,
            "content": "📱 [WhatsApp Enviado]\nTemplate: ola_digite_ok",
            "message_type": 3,
            "content_attributes": {"is_template_log": True},
            "created_at": int(time.time()),
            "sender": {"id": 12, "name": "Atendente", "type": "user"},
        }
    ]

    response = client.post(
        "/api/central/conversas/5/15/responder",
        json={"content": "Olá, você pode me responder?", "is_private": False},
    )
    assert response.status_code == 400
    assert "janela de 24 horas" in response.json()["detail"].lower()
    assert not mock_send.called


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.get_agent_by_email", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.send_message_with_attachments", new_callable=AsyncMock)
def test_permitir_nota_privada_mesmo_com_janela_meta_fechada(
    mock_send,
    mock_get_agent,
    mock_get_msgs,
    mock_val_perm,
    mock_user,
    client,
):
    """Garante que notas privadas internas para a equipe continuam sendo permitidas mesmo fora da janela 24h."""
    mock_user.return_value = Usuario(id="admin-uuid", nome="Atendente", email="atendente@empresa.com", nivel="ADMIN", ativo=True)
    mock_get_agent.return_value = 12
    mock_send.return_value = {"id": 2001}

    mock_get_msgs.return_value = [
        {
            "id": 1050,
            "content": "📱 [WhatsApp Enviado]\nTemplate: ola_digite_ok",
            "message_type": 3,
            "content_attributes": {"is_template_log": True},
            "created_at": int(time.time()),
        }
    ]

    response = client.post(
        "/api/central/conversas/5/15/responder",
        json={"content": "Nota interna: aguardando retorno do cliente.", "is_private": True},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "success"
    assert mock_send.called


@patch("app.routers.central_atendimento.contacts._obter_usuario_atual")
@patch("app.core.chatwoot_service.chatwoot_service.find_latest_conversation_by_phone", new_callable=AsyncMock)
def test_consultar_status_janela_aberta(mock_find_latest, mock_user, client):
    """Valida a detecção em tempo real de Janela de 24h Meta ativa para um telefone com atendimento recente."""
    now_ts = int(time.time())
    mock_user.return_value = Usuario(id=1, nome="Admin", nivel="ADMIN", ativo=True)

    # Simular que a subconta Fiscal (Conta 5) possui conversa recente de 2 horas atrás com can_reply=True
    async def _mock_find(phone_number, account_id, max_age_seconds=86400):
        if account_id == 5:
            return {
                "id": 1050,
                "status": "resolved",
                "activity_time": now_ts - 7200,  # 2 horas atrás
                "is_open": False,
                "is_recent": True,
                "can_reply": True,
            }
        return None

    mock_find_latest.side_effect = _mock_find

    response = client.get("/api/central/janela-status?telefone=%2B5534999991234")
    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "success"
    assert data["janela_aberta"] is True
    assert data["horas_restantes"] >= 21.0
    assert data["ultima_conversa"]["id"] == 1050
    assert data["ultima_conversa"]["account_id"] == 5
    assert data["ultima_conversa"]["area_key"] == "FISCAL"
    assert data["ultima_conversa"]["area_nome"] == "Fiscal"


@patch("app.routers.central_atendimento.contacts._obter_usuario_atual")
@patch("app.core.chatwoot_service.chatwoot_service.find_latest_conversation_by_phone", new_callable=AsyncMock)
def test_consultar_status_janela_fechada(mock_find_latest, mock_user, client):
    """Valida que quando não há conversa recente (<24h), a janela é indicada como fechada."""
    mock_user.return_value = Usuario(id=1, nome="Admin", nivel="ADMIN", ativo=True)
    mock_find_latest.return_value = None

    response = client.get("/api/central/janela-status?telefone=%2B5534988887777")
    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "success"
    assert data["janela_aberta"] is False
    assert data["horas_restantes"] == 0.0
    assert data["ultima_conversa"] is None
