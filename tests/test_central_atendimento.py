import pytest
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.database import get_db, engine
from app.models.usuario import Usuario
from app.models.resposta_rapida import RespostaRapida
from app.models.base import Base, gerar_uuid

# client é fornecido como fixture pelo conftest.py

@pytest.fixture(autouse=True)
def setup_dummy_user(db):
    """Garante que existe ao menos um usuário ativo e as tabelas necessárias no banco."""
    try:
        if db.bind.dialect.name == "postgresql":
            try:
                db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
            except Exception:
                pass
        Base.metadata.create_all(bind=db.get_bind())

        user = db.query(Usuario).filter(Usuario.email == "test_central@saas.com").first()
        if not user:
            user = Usuario(
                id=gerar_uuid(),
                email="test_central@saas.com",
                nome="Atendente Teste Central",
                nivel="ADMIN",
                ativo=True,
                tenant_id=gerar_uuid()
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        else:
            if user.nivel != "ADMIN":
                user.nivel = "ADMIN"
                db.commit()
                db.refresh(user)
        yield user
    finally:
        pass


def test_listar_respostas_rapidas_empty(client):
    response = client.get("/api/central/respostas-rapidas")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "respostas" in data


def test_criar_e_deletar_resposta_rapida(client):
    payload = {
        "atalho": "bomdia",
        "titulo": "Saudação Inicial",
        "conteudo": "Olá! Bom dia, como posso te ajudar hoje?"
    }
    resp_create = client.post("/api/central/respostas-rapidas", json=payload)
    assert resp_create.status_code == 200
    data_create = resp_create.json()
    assert data_create["status"] == "success"
    item = data_create["resposta"]
    assert item["atalho"] == "/bomdia"
    assert item["titulo"] == "Saudação Inicial"

    qr_id = item["id"]

    payload_update = {
        "atalho": "/bomdia_alterado",
        "titulo": "Saudação Alterada",
        "conteudo": "Conteúdo modificado"
    }
    resp_update = client.put(f"/api/central/respostas-rapidas/{qr_id}", json=payload_update)
    assert resp_update.status_code == 200
    assert resp_update.json()["status"] == "success"

    resp_delete = client.delete(f"/api/central/respostas-rapidas/{qr_id}")
    assert resp_delete.status_code == 200
    assert resp_delete.json()["status"] == "success"


@patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock)
def test_listar_conversas_central(mock_req, client):
    import time
    now_ts = int(time.time())
    mock_req.return_value = {
        "data": {
            "payload": [
                {
                    "id": 101,
                    "uuid": "abc-123",
                    "status": "open",
                    "unread_count": 0,
                    "created_at": now_ts,
                    "last_activity_at": now_ts,
                    "can_reply": True,
                    "meta": {
                        "sender": {
                            "name": "Cliente Teste Ativo",
                            "phone_number": "+5534999998888"
                        }
                    },
                    "messages": [{"content": "Olá, preciso de ajuda"}]
                },
                {
                    "id": 102,
                    "uuid": "def-456",
                    "status": "open",
                    "unread_count": 0,
                    "created_at": now_ts,
                    "last_activity_at": now_ts,
                    "can_reply": True,
                    "meta": {
                        "sender": {
                            "name": "Cliente Aguardando Template",
                            "phone_number": "+5534999997777"
                        }
                    },
                    "last_non_activity_message": {
                        "content": "📱 [WhatsApp Enviado]\nTemplate: ola_digite_ok",
                        "content_attributes": {"is_template_log": True}
                    }
                }
            ]
        }
    }

    response = client.get("/api/central/conversas?area=FISCAL&status_filter=open")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "conversations" in data
    assert "areas_permitidas" in data
    assert len(data["conversations"]) == 2
    # Conversa 101: conversa ativa com nome composto (contato + empresa) -> can_reply True e campos separados
    assert data["conversations"][0]["id"] == 101
    assert data["conversations"][0]["can_reply"] is True
    assert data["conversations"][0]["contact_name"] == "Cliente Teste Ativo"
    assert "company_name" in data["conversations"][0]
    # Conversa 102: apenas template enviado (aguardando cliente) -> can_reply deve ser False
    assert data["conversations"][1]["id"] == 102
    assert data["conversations"][1]["can_reply"] is False
    assert data["conversations"][1]["contact_name"] == "Cliente Aguardando Template"


@patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock)
def test_listar_conversas_central_deduplica_mesmo_cliente_na_mesma_conta(mock_req, mock_toggle, client):
    from app.routers.central_atendimento.conversations import _CONVERSAS_CACHE
    _CONVERSAS_CACHE.clear()
    import time
    now_ts = int(time.time())
    # Duas conversas com o mesmo telefone na mesma conta (Conta 3 Societário): #77 (antiga) e #86 (recente)
    mock_req.return_value = {
        "data": {
            "payload": [
                {
                    "id": 77,
                    "uuid": "uuid-77",
                    "status": "open",
                    "unread_count": 0,
                    "created_at": now_ts - 500,
                    "last_activity_at": now_ts - 100,
                    "can_reply": True,
                    "meta": {
                        "sender": {
                            "name": "Impertec Uberaba",
                            "phone_number": "+5534988173434"
                        }
                    },
                    "messages": [{"content": "Mensagem antiga"}]
                },
                {
                    "id": 86,
                    "uuid": "uuid-86",
                    "status": "open",
                    "unread_count": 1,
                    "created_at": now_ts,
                    "last_activity_at": now_ts,
                    "can_reply": True,
                    "meta": {
                        "sender": {
                            "name": "Impertec Uberaba",
                            "phone_number": "+5534988173434"
                        }
                    },
                    "messages": [{"content": "Alriane preciso falar com alguém no fiscal"}]
                }
            ]
        }
    }
    mock_toggle.return_value = True

    response = client.get("/api/central/conversas?area=SOCIETARIO&status_filter=open")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    # Apenas 1 conversa deve ser retornada: a mais recente (#86)
    assert len(data["conversations"]) == 1
    assert data["conversations"][0]["id"] == 86


@patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock)
def test_listar_conversas_central_deduplica_global_entre_setores(mock_req, mock_toggle, client):
    from app.routers.central_atendimento.conversations import _CONVERSAS_CACHE
    _CONVERSAS_CACHE.clear()
    import time
    now_ts = int(time.time())

    async def _mock_request_side_effect(method, endpoint, **kwargs):
        acc = kwargs.get("account_id")
        if acc == 5:
            return {
                "data": {
                    "payload": [{
                        "id": 44,
                        "uuid": "uuid-44",
                        "status": "open",
                        "unread_count": 0,
                        "created_at": now_ts - 1000,
                        "last_activity_at": now_ts - 500,
                        "can_reply": True,
                        "meta": {
                            "sender": {
                                "name": "Poliana Hana",
                                "phone_number": "+5534999955578"
                            }
                        },
                        "messages": [{"content": "Mensagem fiscal antiga"}]
                    }]
                }
            }
        elif acc == 3:
            return {
                "data": {
                    "payload": [{
                        "id": 118,
                        "uuid": "uuid-118",
                        "status": "open",
                        "unread_count": 1,
                        "created_at": now_ts,
                        "last_activity_at": now_ts,
                        "can_reply": True,
                        "meta": {
                            "sender": {
                                "name": "Poliana Hana",
                                "phone_number": "+5534999955578"
                            }
                        },
                        "messages": [{"content": "Nova demanda societário"}]
                    }]
                }
            }
        return {"data": {"payload": []}}

    mock_req.side_effect = _mock_request_side_effect
    mock_toggle.return_value = True

    response = client.get("/api/central/conversas?area=ALL&status_filter=open")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    conv_ids = [c["id"] for c in data["conversations"]]
    assert 118 in conv_ids
    assert 44 not in conv_ids
    assert len(data["conversations"]) == 1


def test_resolve_other_conversations_for_phone_com_keep_zero():
    import asyncio
    from app.core.chatwoot_service import chatwoot_service

    async def _run():
        with patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as mock_req, \
             patch.object(chatwoot_service, "toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
             patch.object(chatwoot_service, "add_conversation_labels", new_callable=AsyncMock) as mock_labels:

            mock_toggle.return_value = True
            mock_labels.return_value = True

            async def _req_side_effect(method, endpoint, **kwargs):
                if "contacts/search" in endpoint:
                    return [{"id": 1659, "phone_number": "+5534999955578"}]
                elif "contacts/1659/conversations" in endpoint:
                    return [{"id": 44, "status": "open"}]
                return None

            mock_req.side_effect = _req_side_effect

            closed = await chatwoot_service.resolve_other_conversations_for_phone(
                phone_number="+5534999955578",
                keep_conversation_id=0,
                account_id=5
            )
            assert closed == 1
            mock_toggle.assert_called_once_with(44, status="resolved", account_id=5)

    asyncio.run(_run())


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
    import time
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
        "is_private": "false"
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


@patch("app.routers.central_atendimento.conversations._obter_usuario_atual")
def test_vedacao_acesso_pasta_nao_autorizada(mock_user, client, db):
    """Garante que usuário comum do departamento SOCIETARIO não consegue acessar a pasta DIRETORIA."""
    from app.models.equipe import Equipe, UsuarioEquipe
    user_societario = Usuario(
        id=gerar_uuid(),
        email="societario_test_user@saas.com",
        nome="Alriane Societario Teste",
        nivel="USER",
        ativo=True,
        tenant_id=gerar_uuid()
    )
    db.add(user_societario)
    db.commit()

    eq = Equipe(nome="Equipe Societário Teste", departamento="SOCIETARIO", tenant_id=user_societario.tenant_id)
    db.add(eq)
    db.commit()

    ue = UsuarioEquipe(equipe_id=eq.id, usuario_id=user_societario.id, tenant_id=user_societario.tenant_id)
    db.add(ue)
    db.commit()

    mock_user.return_value = user_societario

    # Tentativa de listar a pasta DIRETORIA deve retornar 403 Forbidden
    resp_diretoria = client.get("/api/central/conversas?area=DIRETORIA")
    assert resp_diretoria.status_code == 403
    assert "Acesso negado" in resp_diretoria.json()["detail"]

    # Tentativa de listar a pasta SOCIETARIO deve retornar 200 OK
    with patch("app.routers.central_atendimento.conversations.chatwoot_service._request", new_callable=AsyncMock) as mock_req:
        mock_req.return_value = {"payload": []}
        resp_societario = client.get("/api/central/conversas?area=SOCIETARIO")
        assert resp_societario.status_code == 200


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
        tenant_id=gerar_uuid()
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
                    "extension": "png"
                },
                {
                    "id": 11,
                    "data_url": "http://chatwoot-server-us:3000/rails/active_storage/foto_2.jpg",
                    "file_type": "file"
                }
            ]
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
                    "extension": "oga"
                },
                {
                    "id": 21,
                    "data_url": "https://chat.janiopontes.com.br/rails/active_storage/blobs/redirect/gravacao.opus",
                    "file_type": "voice",
                    "content_type": "audio/ogg; codecs=opus"
                }
            ]
        },
        {
            "id": 602,
            "content": "📎 [Áudio enviado pelo cliente]:\n🔗 https://chat.janiopontes.com.br/rails/active_storage/blobs/redirect/rec.oga",
            "message_type": 0,
            "private": False,
            "created_at": 1600000010,
            "attachments": []
        }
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
    client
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
                "phone_number": "+5534999998888"
            }
        }
    }

    payload = {
        "template_name": "primeiro_contato",
        "template_params": ["João"]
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
    client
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
                "phone_number": "+5534988887777"
            }
        }
    }

    payload = {
        "template_name": "primeiro_contato",
        "template_params": ["Diretoria"]
    }

    response = client.post("/api/central/conversas/2/77/enviar-template", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["phone"] == "+5534988887777"
    assert mock_send_template.called
    assert mock_travar.called


@patch("app.routers.central_atendimento.conversations._obter_usuario_atual")
@patch("app.services.central_atendimento.lifecycle.lifecycle_service.executar_limpeza_conversas_expiradas", new_callable=AsyncMock)
def test_limpar_conversas_expiradas_on_demand(mock_limpar, mock_user, client):
    """Testa a rota de limpeza sob demanda de conversas expiradas (+24h)."""
    mock_user.return_value = Usuario(id="admin-uuid", nome="Admin Teste", nivel="ADMIN", ativo=True)
    mock_limpar.return_value = {
        "status": "success",
        "total_encerradas": 5,
        "detalhes_por_conta": {"1": 2, "2": 3}
    }

    response = client.post("/api/central/conversas/limpar-expiradas")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["total_encerradas"] == 5
    assert "5 conversas inativas" in data["message"]
    assert mock_limpar.called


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
    client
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
        "enviar_mensagem_encerramento": True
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
    import asyncio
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
    client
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
        "enviar_mensagem_encerramento": True
    }

    response = client.post("/api/central/conversas/2/88/status", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["new_status"] == "resolved"


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.mark_conversation_as_read", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
def test_validar_janela_meta_expirada_com_erro_reengajamento(
    mock_get_msgs,
    mock_mark_read,
    mock_val_perm,
    mock_user,
    client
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
            "sender": {"id": 12, "name": "Sistema SaaS"}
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
    import asyncio
    from app.core.chatwoot_service import ChatwootService

    svc = ChatwootService()
    svc._cached_whatsapp_creds = None

    async def fake_req(method, endpoint, data=None, account_id=None):
        if account_id == 2:
            # Conta 2 tem apenas inbox API sem provider_config
            return [{"id": 13, "channel_type": "Channel::Api", "provider_config": {}}]
        elif account_id == 1:
            # Conta 1 tem inbox WhatsApp Cloud com credenciais
            return [{
                "id": 1,
                "channel_type": "Channel::Whatsapp",
                "provider_config": {
                    "phone_number_id": "1234567890",
                    "api_key": "meta_fake_token_abc"
                }
            }]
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
    client
):
    """Garante que conversas com apenas templates enviados (cliente ainda não respondeu OK) mantêm can_reply=False."""
    import time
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
            "sender": {"id": 12, "name": "Atendente", "type": "user"}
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
    client
):
    """Garante que tentar enviar mensagem pública quando o cliente ainda não abriu a janela resulta em erro 400."""
    import time
    mock_user.return_value = Usuario(id="admin-uuid", nome="Atendente", email="atendente@empresa.com", nivel="ADMIN", ativo=True)
    
    # Conversa onde só existe o template enviado e o cliente não respondeu
    mock_get_msgs.return_value = [
        {
            "id": 1050,
            "content": "📱 [WhatsApp Enviado]\nTemplate: ola_digite_ok",
            "message_type": 3,
            "content_attributes": {"is_template_log": True},
            "created_at": int(time.time()),
            "sender": {"id": 12, "name": "Atendente", "type": "user"}
        }
    ]

    response = client.post("/api/central/conversas/5/15/responder", json={
        "content": "Olá, você pode me responder?",
        "is_private": False
    })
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
    client
):
    """Garante que notas privadas internas para a equipe continuam sendo permitidas mesmo fora da janela 24h."""
    import time
    mock_user.return_value = Usuario(id="admin-uuid", nome="Atendente", email="atendente@empresa.com", nivel="ADMIN", ativo=True)
    mock_get_agent.return_value = 12
    mock_send.return_value = {"id": 2001}
    
    mock_get_msgs.return_value = [
        {
            "id": 1050,
            "content": "📱 [WhatsApp Enviado]\nTemplate: ola_digite_ok",
            "message_type": 3,
            "content_attributes": {"is_template_log": True},
            "created_at": int(time.time())
        }
    ]

    response = client.post("/api/central/conversas/5/15/responder", json={
        "content": "Nota interna: aguardando retorno do cliente.",
        "is_private": True
    })
    assert response.status_code == 200
    assert response.json()["status"] == "success"
    assert mock_send.called


@patch("app.routers.central_atendimento.messages._obter_usuario_atual")
@patch("app.routers.central_atendimento.messages._validar_permissao_conta")
@patch("app.core.chatwoot_service.chatwoot_service.mark_conversation_as_read", new_callable=AsyncMock)
@patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock)
def test_resiliencia_cache_mensagens_quando_chatwoot_oscila(
    mock_get_msgs,
    mock_mark_read,
    mock_val_perm,
    mock_user,
    client
):
    """Garante que oscilações transitórias do Chatwoot retornam o cache em vez de zerar o histórico na tela."""
    import time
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
    client
):
    """Garante que o envio de uma mensagem invalida o cache para exibição imediata."""
    import time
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
    import asyncio
    from unittest.mock import patch, AsyncMock
    from app.services.central_atendimento.messaging_service import messaging_service
    from app.models.usuario import Usuario

    mock_user = Usuario(id="admin-uuid", nome="Atendente", email="atendente@empresa.com", nivel="ADMIN", ativo=True)
    files = [
        ("doc1.pdf", b"pdf1", "application/pdf"),
        ("doc2.pdf", b"pdf2", "application/pdf")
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
            files_payload=files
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


def test_executar_disparo_multiplo_sucesso(db):
    """Valida o serviço Disparo Múltiplo de templates Meta via broadcast_service sem requisições HTTP reais."""
    import asyncio
    from app.services.central_atendimento.broadcast_service import broadcast_service
    from app.schemas.central_atendimento import DisparoMultiploRequest, DestinatarioDisparoMultiplo
    from app.models.usuario import Usuario

    mock_user = Usuario(id="admin-broadcast", nome="Gestor", email="gestor@empresa.com", nivel="ADMIN", ativo=True)

    payload = DisparoMultiploRequest(
        area="DIRETORIA",
        template_name="primeiro_contato",
        template_params=["{nome}"],
        destinatarios=[
            DestinatarioDisparoMultiplo(contato_id="c1", nome="Empresa Alpha", telefone="+5534999990001"),
            DestinatarioDisparoMultiplo(contato_id="c2", nome="Empresa Beta", telefone="+5534999990002"),
            DestinatarioDisparoMultiplo(contato_id="c3", nome="Sem Telefone", telefone="")
        ]
    )

    with patch("app.services.central_atendimento.broadcast_service.outbound_service.iniciar_conversa_outbound", new_callable=AsyncMock) as mock_outbound, \
         patch("asyncio.sleep", new_callable=AsyncMock):

        mock_outbound.side_effect = [
            {"status": "success", "conversation_id": 1001, "message": "Enviado com sucesso"},
            {"status": "success", "conversation_id": 1002, "message": "Enviado com sucesso"}
        ]

        res = asyncio.run(broadcast_service.executar_disparo_multiplo(
            data=payload,
            user=mock_user,
            db=db
        ))

        assert res["status"] == "success"
        assert res["total"] == 3
        assert res["sucesso"] == 2
        assert res["falha"] == 1
        assert len(res["detalhes"]) == 3
        assert mock_outbound.call_count == 2


def test_rota_api_disparo_multiplo(client):
    """Valida a rota HTTP POST /api/central/disparo-multiplo com mock de broadcast_service."""
    with patch("app.routers.central_atendimento.contacts.broadcast_service.executar_disparo_multiplo", new_callable=AsyncMock) as mock_broadcast:
        mock_broadcast.return_value = {
            "status": "success",
            "total": 1,
            "sucesso": 1,
            "falha": 0,
            "detalhes": [{"contato_id": "1", "nome": "Cliente", "telefone": "123", "status": "enviado"}]
        }

        response = client.post("/api/central/disparo-multiplo", json={
            "area": "COMERCIAL",
            "template_name": "primeiro_contato",
            "template_params": ["{nome}"],
            "destinatarios": [
                {"contato_id": "1", "nome": "Cliente", "telefone": "123"}
            ]
        })

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["total"] == 1
        assert data["sucesso"] == 1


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
                "lastName": "Misson"
            }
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
            "data_url": "https://chat.janiopontes.com.br/rails/active_storage/doc.pdf"
        }
    ]
    res2 = format_relayed_message_content("Segue o documento", atts_arquivo)
    assert "Segue o documento" in res2
    assert "📎 [Anexo enviado pelo cliente]:" in res2
    assert "🔗 https://chat.janiopontes.com.br/rails/active_storage/doc.pdf" in res2


@patch("app.routers.central_atendimento.contacts._obter_usuario_atual")
@patch("app.core.chatwoot_service.chatwoot_service.find_latest_conversation_by_phone", new_callable=AsyncMock)
def test_consultar_status_janela_aberta(mock_find_latest, mock_user, client):
    """Valida a detecção em tempo real de Janela de 24h Meta ativa para um telefone com atendimento recente."""
    import time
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
                "can_reply": True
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


def test_formatar_mensagem_com_atendente_setores():
    """Valida a formatação de cabeçalho de atendente e setor para cada área do SaaS."""
    from app.services.central_atendimento.helpers import formatar_mensagem_com_atendente, resolver_nome_setor
    from app.models.usuario import Usuario
    from app.core.config import settings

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
    from app.models.usuario import Usuario
    from unittest.mock import patch, AsyncMock
    import asyncio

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
            is_private=True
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
    from app.models.usuario import Usuario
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
                "avatar_url": "https://chat.example.com/avatar.png"
            },
            "attachments": []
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


def test_conversas_separa_nome_contato_e_empresa(client):
    """Valida a separação precisa de nome do cliente e empresa para exibição nos cards do painel central."""
    from app.routers.central_atendimento.conversations import _resolver_info_por_telefone, _CONVERSAS_CACHE
    import time

    # 1. Teste de resolução direta com dicionário de mapa
    mapa_teste = {
        "99998888": {
            "name": "Maria Silva",
            "company": "Padaria Estrela",
            "display": "Maria Silva (Padaria Estrela)"
        },
        "99997777": {
            "name": "Padaria Estrela",
            "company": "Padaria Estrela",
            "display": "Padaria Estrela"
        }
    }
    info1 = _resolver_info_por_telefone("+5534999998888", mapa_teste)
    assert info1["name"] == "Maria Silva"
    assert info1["company"] == "Padaria Estrela"
    assert info1["display"] == "Maria Silva (Padaria Estrela)"

    info2 = _resolver_info_por_telefone("+5534999997777", mapa_teste)
    assert info2["name"] == "Padaria Estrela"
    assert info2["company"] == "Padaria Estrela"

    # Fallback quando mapa é string no formato 'Nome (Empresa)'
    mapa_legado = {"99996666": "João Souza (Auto Peças Ltda)"}
    info3 = _resolver_info_por_telefone("+5534999996666", mapa_legado)
    assert info3["name"] == "João Souza"
    assert info3["company"] == "Auto Peças Ltda"

    # 2. Teste via rota /api/central/conversas com mock
    _CONVERSAS_CACHE.clear()
    now_ts = int(time.time())
    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req:
        mock_req.return_value = {
            "data": {
                "payload": [
                    {
                        "id": 555,
                        "uuid": "xyz-555",
                        "status": "open",
                        "unread_count": 0,
                        "created_at": now_ts,
                        "last_activity_at": now_ts,
                        "can_reply": True,
                        "meta": {
                            "sender": {
                                "name": "Fernanda Lima (Contabilidade Alfa)",
                                "phone_number": "+5534988881111"
                            }
                        },
                        "messages": [{"content": "Olá, tudo bem?"}]
                    }
                ]
            }
        }
        resp = client.get("/api/central/conversas?area=FISCAL&status_filter=open")
        assert resp.status_code == 200
        res_data = resp.json()
        assert res_data["status"] == "success"
        conv = res_data["conversations"][0]
        assert conv["id"] == 555
        assert conv["contact_name"] == "Fernanda Lima"
        assert conv["company_name"] == "Contabilidade Alfa"
        assert conv["client_name"] == "Fernanda Lima (Contabilidade Alfa)"


def test_get_conversation_messages_paginacao_completa():
    """Garante que conversas com 20+ mensagens paginam via cursor 'before' para carregar todo o histórico."""
    import asyncio
    from unittest.mock import AsyncMock, patch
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
    import asyncio
    from app.models.usuario import Usuario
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


















