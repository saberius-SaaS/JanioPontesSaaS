import asyncio
import time
from unittest.mock import AsyncMock, patch

from app.models.base import gerar_uuid
from app.models.usuario import Usuario


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.assign_to_agent_id", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.send_message_with_attachments", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.get_agent_by_email", new_callable=AsyncMock)
def test_responder_conversa_com_anexo(mock_get_agent, mock_send, mock_assign, mock_toggle, mock_labels, mock_get_msgs, mock_req, mock_perm, mock_user, client):
    mock_user.return_value = Usuario(id="admin-uuid", nome="Atendente Teste", email="test@empresa.com", nivel="ADMIN", ativo=True)
    mock_req.return_value = {"id": 101, "meta": {"sender": {"phone_number": "+5534999998888"}}}
    mock_get_agent.return_value = 12
    mock_send.return_value = {"id": 999}
    mock_assign.return_value = True
    mock_toggle.return_value = True
    mock_labels.return_value = True
    # Mock de mensagem recente do cliente abrindo a janela 24h
    mock_get_msgs.return_value = [
        {"id": 1, "content": "Olá", "message_type": 0, "created_at": int(time.time())}
    ]

    files = [
        ("files", ("comprovante.png", b"fake_png_data", "image/png"))
    ]
    data = {
        "content": "Segue o comprovante solicitado.",
        "is_private": "false",
    }

    response = client.post("/api/central/conversas/1/101/responder", data=data, files=files)
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["status"] == "success"
    assert res_data["message_id"] == 999
    assert mock_send.called
    assert mock_assign.called
    assert mock_toggle.called
    assert mock_labels.called


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
def test_vedacao_mensagens_conta_nao_autorizada(mock_get_msgs, mock_user, client, db):
    """Garante que usuário comum sem permissão na conta recebe 403 ao tentar ver mensagens."""
    user_sem_equipe = Usuario(
        id=gerar_uuid(),
        email="sem_equipe_user@saas.com",
        nome="Usuário Sem Equipe",
        nivel="USER",
        ativo=True,
        tenant_id=gerar_uuid(),
    )
    db.add(user_sem_equipe)
    db.commit()

    mock_user.return_value = user_sem_equipe
    mock_get_msgs.return_value = []

    # Conta 6 (Diretoria) fora das permissões de um usuário comum sem equipe
    resp = client.get("/api/central/conversas/6/999/mensagens")
    assert resp.status_code == 403
    assert "Acesso negado" in resp.json()["detail"]
    assert not mock_get_msgs.called


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
def test_normalizacao_anexos_mensagens(mock_get_msgs, mock_perm, mock_user, client):
    """Garante que URLs relativas e do servidor interno de anexos são convertidas para HTTPS Chatwoot oficial."""
    mock_get_msgs.return_value = [
        {
            "id": 501,
            "content": "Segue a foto",
            "message_type": 0,
            "private": False,
            "created_at": 1600000000,
            "attachments": [
                {
                    "id": 10,
                    "data_url": "/rails/active_storage/blobs/redirect/foto_1.png",
                    "file_type": None,
                    "extension": "png",
                },
                {
                    "id": 11,
                    "data_url": "http://chatwoot-server-us:3000/rails/active_storage/foto_2.jpg",
                    "file_type": "file",
                },
            ],
        }
    ]

    response = client.get("/api/central/conversas/1/101/mensagens")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"

    msgs = data["payload"]
    assert len(msgs) == 1
    atts = msgs[0]["attachments"]
    assert len(atts) == 2

    # Verifica URL 1 (Relativa -> HTTPS Oficial)
    assert atts[0]["data_url"].startswith("https://chat.janiopontes.com.br/rails/active_storage/")
    assert atts[0]["file_type"] == "image"

    # Verifica URL 2 (Interna HTTP -> HTTPS Oficial)
    assert atts[1]["data_url"].startswith("https://chat.janiopontes.com.br/rails/active_storage/")
    assert atts[1]["file_type"] == "image"


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.mark_conversation_as_read", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
def test_normalizacao_anexos_audio_whatsapp(mock_get_msgs, mock_mark_read, mock_perm, mock_user, client):
    """Garante que áudios do WhatsApp (.oga, .opus, voice, etc.) são identificados com file_type='audio' para reprodução inline."""
    mock_get_msgs.return_value = [
        {
            "id": 601,
            "content": "Segue o áudio enviado",
            "message_type": 0,
            "private": False,
            "created_at": 1600000000,
            "attachments": [
                {
                    "id": 20,
                    "data_url": "/rails/active_storage/blobs/redirect/audio_1.oga",
                    "file_type": "file",
                    "extension": "oga",
                },
                {
                    "id": 21,
                    "data_url": "https://chat.janiopontes.com.br/rails/active_storage/blobs/redirect/gravacao.opus",
                    "file_type": "voice",
                    "content_type": "audio/ogg; codecs=opus",
                },
            ],
        },
        {
            "id": 602,
            "content": "📎 [Áudio enviado pelo cliente]:\n🔗 https://chat.janiopontes.com.br/rails/active_storage/blobs/redirect/rec.oga",
            "message_type": 0,
            "private": False,
            "created_at": 1600000010,
            "attachments": [],
        },
    ]

    response = client.get("/api/central/conversas/1/102/mensagens")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"

    msgs = data["payload"]
    assert len(msgs) == 2

    # Mensagem 1: dois anexos de áudio (.oga e .opus)
    atts_msg1 = msgs[0]["attachments"]
    assert len(atts_msg1) == 2
    assert atts_msg1[0]["file_type"] == "audio"
    assert atts_msg1[0]["data_url"].startswith("https://chat.janiopontes.com.br/")
    assert atts_msg1[1]["file_type"] == "audio"

    # Mensagem 2: áudio relay extraído do texto com URL .oga
    atts_msg2 = msgs[1]["attachments"]
    assert len(atts_msg2) == 1
    assert atts_msg2[0]["file_type"] == "audio"
    assert atts_msg2[0]["data_url"] == "https://chat.janiopontes.com.br/rails/active_storage/blobs/redirect/rec.oga"
    # Garante que o texto da mensagem foi limpo sem sobrar marcadores brutos
    assert "https://" not in msgs[1]["content"]
    assert "📎" not in msgs[1]["content"]


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.mark_conversation_as_read", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
def test_resiliencia_cache_mensagens_quando_chatwoot_oscila(
    mock_get_msgs,
    mock_mark_read,
    mock_val_perm,
    mock_user,
    client,
):
    """Garante que oscilações transitórias do Chatwoot retornam o cache em vez de zerar o histórico na tela."""
    from app.routers.central_atendimento.messages import _MESSAGES_CACHE

    mock_user.return_value = Usuario(id="admin-uuid", nome="Atendente Teste", email="test@empresa.com", nivel="ADMIN", ativo=True)
    mock_mark_read.return_value = True

    # 1. Primeira chamada com sucesso popula o cache
    mock_get_msgs.return_value = [
        {"id": 888, "content": "Mensagem válida recebida", "message_type": 0, "created_at": int(time.time())}
    ]
    resp1 = client.get("/api/central/conversas/1/555/mensagens")
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert data1["status"] == "success"
    assert len(data1["payload"]) == 1
    assert data1["payload"][0]["id"] == 888

    # 2. Segunda chamada simula oscilação temporária do Chatwoot (retornando None)
    mock_get_msgs.return_value = None
    resp2 = client.get("/api/central/conversas/1/555/mensagens")
    assert resp2.status_code == 200
    data2 = resp2.json()
    # Não zera a lista de mensagens na UI!
    assert data2["status"] == "success"
    assert len(data2["payload"]) == 1
    assert data2["payload"][0]["id"] == 888

    # Limpa cache do teste
    _MESSAGES_CACHE.pop((1, 555), None)


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.mark_conversation_as_read", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
@patch("app.routers.central_atendimento.messages.messaging_service.enviar_mensagem_central", new_callable=AsyncMock)
def test_invalidacao_cache_ao_enviar_mensagem(
    mock_send_msg,
    mock_get_msgs,
    mock_mark_read,
    mock_val_perm,
    mock_user,
    client,
):
    """Garante que o envio de uma mensagem invalida o cache para exibição imediata."""
    from app.routers.central_atendimento.messages import _MESSAGES_CACHE

    mock_user.return_value = Usuario(id="admin-uuid", nome="Atendente Teste", email="test@empresa.com", nivel="ADMIN", ativo=True)
    mock_mark_read.return_value = True
    mock_send_msg.return_value = {"status": "success", "id": 999}

    # 1. Consulta inicial popula o cache
    mock_get_msgs.return_value = [
        {"id": 888, "content": "Primeira mensagem", "message_type": 0, "created_at": int(time.time())}
    ]
    resp1 = client.get("/api/central/conversas/1/777/mensagens")
    assert resp1.status_code == 200
    assert (1, 777) in _MESSAGES_CACHE

    # 2. Envio de mensagem aciona invalidar_cache_mensagens
    resp2 = client.post("/api/central/conversas/1/777/responder", json={"content": "Resposta do atendente", "is_private": False})
    assert resp2.status_code == 200
    assert (1, 777) not in _MESSAGES_CACHE


def test_envio_multiplos_anexos_sequenciais():
    """Garante que o messaging_service despacha múltiplos arquivos individualmente para o WhatsApp."""
    from app.services.central_atendimento.messaging_service import messaging_service

    mock_user = Usuario(id="admin-uuid", nome="Atendente", email="atendente@empresa.com", nivel="ADMIN", ativo=True)
    files = [
        ("doc1.pdf", b"pdf1", "application/pdf"),
        ("doc2.pdf", b"pdf2", "application/pdf"),
    ]

    with patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock) as mock_get_msgs, \
         patch("app.core.chatwoot_service.chatwoot_service.get_agent_by_email", new_callable=AsyncMock) as mock_agent, \
         patch("app.core.chatwoot_service.chatwoot_service.send_message_with_attachments", new_callable=AsyncMock) as mock_send, \
         patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock), \
         patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock), \
         patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("asyncio.sleep", new_callable=AsyncMock):

        mock_get_msgs.return_value = [{"id": 1, "message_type": 0, "content": "olá"}]
        mock_agent.return_value = 10
        mock_send.return_value = {"id": 101}
        mock_req.return_value = {"id": 55, "meta": {"sender": {"phone_number": "+5534999998888"}}}

        res = asyncio.run(messaging_service.enviar_mensagem_central(
            conversation_id=55,
            account_id=2,
            user=mock_user,
            content="Segue relatórios",
            is_private=False,
            files_payload=files,
        ))

        assert res["status"] == "success"
        # Deve ter sido chamado 2 vezes (uma vez para cada anexo)
        assert mock_send.call_count == 2
        # Primeira chamada com o texto e cabeçalho de atendente
        assert mock_send.call_args_list[0].kwargs["content"] == "*Atendente - Diretoria:*\nSegue relatórios"
        assert mock_send.call_args_list[0].kwargs["files"] == [files[0]]
        # Segunda chamada com conteúdo vazio
        assert mock_send.call_args_list[1].kwargs["content"] == ""
        assert mock_send.call_args_list[1].kwargs["files"] == [files[1]]


def test_get_conversation_messages_paginacao_completa():
    """Garante que conversas com 20+ mensagens paginam via cursor 'before' para carregar todo o histórico."""
    from app.core.chatwoot_service import chatwoot_service

    page1 = [{"id": i, "content": f"Mensagem {i}", "created_at": 1000 + i} for i in range(21, 41)]
    page2 = [{"id": i, "content": f"Mensagem {i}", "created_at": 1000 + i} for i in range(1, 21)]

    async def mock_request(method, endpoint, *args, **kwargs):
        if "before=" in endpoint:
            return {"payload": page2}
        return {"payload": page1}

    with patch.object(chatwoot_service, "_request", new=AsyncMock(side_effect=mock_request)):
        result = asyncio.run(chatwoot_service.get_conversation_messages(conversation_id=123, account_id=1))
        assert result is not None
        payload = result["payload"] if isinstance(result, dict) else result
        assert len(payload) == 40
        ids = {m["id"] for m in payload}
        assert ids == set(range(1, 41))


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.mark_conversation_as_read", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
def test_obter_mensagens_conversa_timeout_retorna_erro_amigavel(mock_get_msgs, mock_mark_read, mock_perm, mock_user, client):
    """Garante que lentidao ou timeout na busca de mensagens retorna status error com HTTP 200 sem estourar 500."""
    mock_user.return_value = Usuario(id="u1", nome="Alriane", nivel="ADMIN", ativo=True)
    mock_perm.return_value = True
    mock_mark_read.return_value = True

    mock_get_msgs.side_effect = asyncio.TimeoutError()

    response = client.get("/api/central/conversas/1/999/mensagens")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "error"
    assert "Tempo limite" in data["message"]
    assert data["payload"] == []
