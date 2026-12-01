import asyncio
from unittest.mock import AsyncMock, patch

from app.models.usuario import Usuario


@patch("app.routers.central_atendimento.conversations._obter_usuario_atual")
@patch("app.routers.central_atendimento.conversations._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.get_agent_by_email", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.send_message_with_attachments", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock)
@patch("app.services.central_atendimento.lifecycle.lifecycle_service.sincronizar_encerramento_conta_principal", new_callable=AsyncMock)
def test_alterar_status_conversa_encerrar_envia_mensagem_padrao(
    mock_sync,
    mock_req,
    mock_labels,
    mock_toggle,
    mock_send_msg,
    mock_get_agent,
    mock_val_perm,
    mock_user,
    client,
):
    """Garante que ao encerrar a conversa via botão 'Encerrar', a mensagem padrão de despedida é disparada ao cliente."""
    mock_user.return_value = Usuario(id="admin-uuid", nome="Atendente Silva", email="silva@empresa.com", nivel="ADMIN", ativo=True)
    mock_get_agent.return_value = 42
    mock_send_msg.return_value = {"id": 1001, "content": "Seu atendimento foi concluído!"}
    mock_toggle.return_value = True
    mock_labels.return_value = True
    mock_req.return_value = {"id": 77, "meta": {"sender": {"phone_number": "+5534988887777"}}}
    mock_sync.return_value = True

    payload = {
        "status": "resolved",
        "enviar_mensagem_encerramento": True,
    }

    response = client.post("/api/central/conversas/2/77/status", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["new_status"] == "resolved"

    # Valida envio da mensagem padrão de encerramento
    assert mock_send_msg.called
    call_kwargs = mock_send_msg.call_args.kwargs
    assert call_kwargs["conversation_id"] == 77
    assert "Seu atendimento foi concluído!" in call_kwargs["content"]
    assert call_kwargs["is_private"] is False
    assert call_kwargs["sender_name"] == "Atendente Silva"

    # Valida alteração de status e sincronização
    assert mock_toggle.called
    assert mock_toggle.call_args.kwargs["status"] == "resolved"
    assert mock_sync.called


def test_chatwoot_service_toggle_conversation_status_formatos():
    """Valida o parser de respostas do Chatwoot ao alternar status com formatos reais da API."""
    from app.core.chatwoot_service import chatwoot_service

    # Formato real da API Chatwoot v1: {"payload": {"success": true, "current_status": "resolved"}}
    with patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as mock_req:
        mock_req.return_value = {"payload": {"success": True, "current_status": "resolved", "conversation_id": 99}}
        res = asyncio.run(chatwoot_service.toggle_conversation_status(99, "resolved", account_id=2))
        assert res is True

    # Formato direto com current_status
    with patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as mock_req:
        mock_req.return_value = {"success": True, "current_status": "open"}
        res = asyncio.run(chatwoot_service.toggle_conversation_status(99, "open", account_id=2))
        assert res is True

    # Formato com erro retornado pelo Chatwoot
    with patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as mock_req:
        mock_req.return_value = {"error": "Conversa já finalizada"}
        res = asyncio.run(chatwoot_service.toggle_conversation_status(99, "resolved", account_id=2))
        assert res is False

    # Falha de conexão / None
    with patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as mock_req:
        mock_req.return_value = None
        res = asyncio.run(chatwoot_service.toggle_conversation_status(99, "resolved", account_id=2))
        assert res is False


@patch("app.routers.central_atendimento.conversations._obter_usuario_atual")
@patch("app.routers.central_atendimento.conversations._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.get_agent_by_email", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.send_message_with_attachments", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock)
@patch("app.services.central_atendimento.lifecycle.lifecycle_service.sincronizar_encerramento_conta_principal", new_callable=AsyncMock)
def test_alterar_status_conversa_com_resposta_real_chatwoot(
    mock_sync,
    mock_labels,
    mock_req,
    mock_send_msg,
    mock_get_agent,
    mock_val_perm,
    mock_user,
    client,
):
    """Garante que a rota /status processa com sucesso o payload real do Chatwoot (sem mockar toggle_conversation_status)."""
    mock_user.return_value = Usuario(id="admin-uuid", nome="Atendente Silva", email="silva@empresa.com", nivel="ADMIN", ativo=True)
    mock_get_agent.return_value = 42
    mock_send_msg.return_value = {"id": 1001, "content": "Seu atendimento foi concluído!"}
    mock_labels.return_value = True
    mock_sync.return_value = True

    # Simula retorno real do Chatwoot no endpoint toggle_status
    async def fake_request(method, endpoint, data=None, account_id=None):
        if "toggle_status" in endpoint:
            return {"payload": {"success": True, "current_status": "resolved", "conversation_id": 88}}
        if "conversations/88" in endpoint:
            return {"id": 88, "meta": {"sender": {"phone_number": "+5534988887777"}}}
        return {"status": "success"}

    mock_req.side_effect = fake_request

    payload = {
        "status": "resolved",
        "enviar_mensagem_encerramento": True,
    }

    response = client.post("/api/central/conversas/2/88/status", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["new_status"] == "resolved"


def test_format_relayed_message_content_contato_e_anexos():
    """Valida a formatação de mensagens retransmitidas para contatos compartilhados e mídias."""
    from app.services.central_atendimento.helpers import format_relayed_message_content

    # Cenário 1: Contato compartilhado via WhatsApp
    atts_contato = [
        {
            "id": 185,
            "file_type": "contact",
            "fallback_title": "+55 34 9978-3229",
            "meta": {
                "firstName": "Fernando",
                "lastName": "Misson",
            },
        }
    ]
    res1 = format_relayed_message_content("Fernando Misson", atts_contato)
    assert "👤 [Contato Compartilhado]" in res1
    assert "Nome: Fernando Misson" in res1
    assert "Telefone: +55 34 9978-3229" in res1

    # Cenário 2: Anexo de arquivo comum com URL
    atts_arquivo = [
        {
            "id": 186,
            "file_type": "file",
            "data_url": "https://chat.janiopontes.com.br/rails/active_storage/doc.pdf",
        }
    ]
    res2 = format_relayed_message_content("Segue o documento", atts_arquivo)
    assert "Segue o documento" in res2
    assert "📎 [Anexo enviado pelo cliente]:" in res2
    assert "🔗 https://chat.janiopontes.com.br/rails/active_storage/doc.pdf" in res2


def test_formatar_mensagem_com_atendente_setores():
    """Valida a formatação de cabeçalho de atendente e setor para cada área do SaaS."""
    from app.core.config import settings
    from app.services.central_atendimento.helpers import formatar_mensagem_com_atendente

    user_janio = Usuario(id="u1", nome="Janio Pontes", nivel="ADMIN", ativo=True)
    user_lucas = Usuario(id="u2", nome="Lucas Fernandes", nivel="USER", ativo=True)

    # 1. Diretoria (Conta 2)
    msg1 = formatar_mensagem_com_atendente("Olá, bom dia!", user_janio, account_id=settings.CHATWOOT_ACCOUNT_DIRETORIA)
    assert msg1 == "*Janio Pontes - Diretoria:*\nOlá, bom dia!"

    # 2. Fiscal (Conta 5)
    msg2 = formatar_mensagem_com_atendente("Segue guia DAS em anexo.", user_lucas, account_id=settings.CHATWOOT_ACCOUNT_FISCAL)
    assert msg2 == "*Lucas Fernandes - Fiscal:*\nSegue guia DAS em anexo."

    # 3. Societário (Conta 3)
    msg3 = formatar_mensagem_com_atendente("Contrato social protocolado.", user_lucas, account_id=settings.CHATWOOT_ACCOUNT_SOCIETARIO)
    assert msg3 == "*Lucas Fernandes - Societário:*\nContrato social protocolado."

    # 4. Pessoal (Conta 4)
    msg4 = formatar_mensagem_com_atendente("Folha processada.", user_lucas, account_id=settings.CHATWOOT_ACCOUNT_PESSOAL)
    assert msg4 == "*Lucas Fernandes - Pessoal:*\nFolha processada."

    # 5. Contábil (Conta 6)
    msg5 = formatar_mensagem_com_atendente("Balancete fechado.", user_lucas, account_id=settings.CHATWOOT_ACCOUNT_CONTABIL)
    assert msg5 == "*Lucas Fernandes - Contábil:*\nBalancete fechado."

    # 6. Via parâmetro explícito 'area'
    msg6 = formatar_mensagem_com_atendente("Teste de área", user_janio, area="FISCAL")
    assert msg6 == "*Janio Pontes - Fiscal:*\nTeste de área"


def test_formatar_mensagem_com_atendente_regras_blindagem():
    """Valida preservação de atalhos de comando (#f, #s), notas privadas e prevenção de duplicação."""
    from app.services.central_atendimento.helpers import formatar_mensagem_com_atendente
    from app.services.central_atendimento.messaging_service import messaging_service

    user = Usuario(id="u1", nome="Janio Pontes", nivel="ADMIN", ativo=True)

    # 1. Atalhos de transferência não devem receber cabeçalho para não quebrar parser de comandos
    assert formatar_mensagem_com_atendente("#f", user, account_id=2) == "#f"
    assert formatar_mensagem_com_atendente("#fiscal", user, account_id=2) == "#fiscal"
    assert formatar_mensagem_com_atendente("#societario", user, account_id=2) == "#societario"

    # 2. Prevenção de duplicação de cabeçalho
    msg_ja_formatada = "*Janio Pontes - Diretoria:*\nOlá, já respondi anteriormente."
    assert formatar_mensagem_com_atendente(msg_ja_formatada, user, account_id=2) == msg_ja_formatada

    # 3. Textos vazios
    assert formatar_mensagem_com_atendente("", user, account_id=2) == ""
    assert formatar_mensagem_com_atendente(None, user, account_id=2) == ""

    # 4. Nota Privada via messaging_service não deve injetar cabeçalho
    with patch("app.core.chatwoot_service.chatwoot_service.get_agent_by_email", new_callable=AsyncMock) as mock_agent, \
         patch("app.core.chatwoot_service.chatwoot_service.send_message_with_attachments", new_callable=AsyncMock) as mock_send:

        mock_agent.return_value = 10
        mock_send.return_value = {"id": 200}

        res = asyncio.run(messaging_service.enviar_mensagem_central(
            conversation_id=99,
            account_id=2,
            user=user,
            content="Nota interna sigilosa da equipe",
            is_private=True,
        ))

        assert res["status"] == "success"
        # Conteúdo em nota privada permanece inalterado (sem prefixo público de WhatsApp)
        assert mock_send.call_args.kwargs["content"] == "Nota interna sigilosa da equipe"
        assert mock_send.call_args.kwargs["is_private"] is True


def test_remover_cabecalho_atendente():
    """Valida que remover_cabecalho_atendente limpa perfeitamente o cabeçalho injetado para o WhatsApp."""
    from app.services.central_atendimento.helpers import remover_cabecalho_atendente

    # Caso padrão com quebra de linha
    raw_1 = "*Alriane - Societário:*\nTemos das notas emitidas, somente mas nada detalhado."
    assert remover_cabecalho_atendente(raw_1) == "Temos das notas emitidas, somente mas nada detalhado."

    # Caso com espaço após dois pontos
    raw_2 = "*Janio Pontes - Diretoria:* Olá, bom dia!"
    assert remover_cabecalho_atendente(raw_2) == "Olá, bom dia!"

    # Mensagem multilinha
    raw_3 = "*Lucas - Fiscal:*\nLinha 1\nLinha 2\nLinha 3"
    assert remover_cabecalho_atendente(raw_3) == "Linha 1\nLinha 2\nLinha 3"

    # Mensagem sem cabeçalho (deve permanecer intacta)
    raw_4 = "Temos das notas emitidas, somente mas nada detalhado."
    assert remover_cabecalho_atendente(raw_4) == raw_4

    # Mensagem com formatação normal de negrito no meio
    raw_5 = "Segue a *guia DAS* para pagamento."
    assert remover_cabecalho_atendente(raw_5) == raw_5

    # Mensagens vazias ou nulas
    assert remover_cabecalho_atendente("") == ""
    assert remover_cabecalho_atendente(None) == ""


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.mark_conversation_as_read", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
def test_obter_mensagens_conversa_remove_cabecalho_para_painel(mock_get_msgs, mock_mark_read, mock_perm, mock_user, client):
    """Garante que a API de mensagens da Central limpa o prefixo do atendente no texto e preserva o nome no sender."""
    mock_user.return_value = Usuario(id="u1", nome="Alriane", nivel="ADMIN", ativo=True)
    mock_perm.return_value = True
    mock_mark_read.return_value = True

    mock_get_msgs.return_value = [
        {
            "id": 9991,
            "content": "*Alriane - Societário:*\nTemos das notas emitidas, somente mas nada detalhado.",
            "message_type": 1,
            "private": False,
            "created_at": 1600000000,
            "sender": {
                "id": 12,
                "name": "Alriane",
                "avatar_url": "https://chat.example.com/avatar.png",
            },
            "attachments": [],
        }
    ]

    response = client.get("/api/central/conversas/1/888/mensagens")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"

    msgs = data["payload"]
    assert len(msgs) == 1
    # O conteúdo exibido no painel deve vir limpo (sem duplicar *Alriane - Societário:*)
    assert msgs[0]["content"] == "Temos das notas emitidas, somente mas nada detalhado."
    # O sender mantém o nome do atendente para o avatar do painel
    assert msgs[0]["sender"]["name"] == "Alriane"
