import asyncio
import time
from unittest.mock import AsyncMock, patch

from app.models.base import gerar_uuid
from app.models.usuario import Usuario


@patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock)
def test_listar_conversas_central(mock_req, client):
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
                            "phone_number": "+5534999998888",
                        }
                    },
                    "messages": [{"content": "Olá, preciso de ajuda"}],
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
                            "phone_number": "+5534999997777",
                        }
                    },
                    "last_non_activity_message": {
                        "content": "📱 [WhatsApp Enviado]\nTemplate: ola_digite_ok",
                        "content_attributes": {"is_template_log": True},
                    },
                },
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
                            "phone_number": "+5534988173434",
                        }
                    },
                    "messages": [{"content": "Mensagem antiga"}],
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
                            "phone_number": "+5534988173434",
                        }
                    },
                    "messages": [{"content": "Alriane preciso falar com alguém no fiscal"}],
                },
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
    now_ts = int(time.time())

    async def _mock_request_side_effect(method, endpoint, **kwargs):
        acc = kwargs.get("account_id")
        if acc == 5:
            return {
                "data": {
                    "payload": [
                        {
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
                                    "phone_number": "+5534999955578",
                                }
                            },
                            "messages": [{"content": "Mensagem fiscal antiga"}],
                        }
                    ]
                }
            }
        elif acc == 3:
            return {
                "data": {
                    "payload": [
                        {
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
                                    "phone_number": "+5534999955578",
                                }
                            },
                            "messages": [{"content": "Nova demanda societário"}],
                        }
                    ]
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
                account_id=5,
            )
            assert closed == 1
            mock_toggle.assert_called_once_with(44, status="resolved", account_id=5)

    asyncio.run(_run())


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
        tenant_id=gerar_uuid(),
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


@patch("app.routers.central_atendimento.conversations._obter_usuario_atual")
@patch("app.services.central_atendimento.lifecycle.lifecycle_service.executar_limpeza_conversas_expiradas", new_callable=AsyncMock)
def test_limpar_conversas_expiradas_on_demand(mock_limpar, mock_user, client):
    """Testa a rota de limpeza sob demanda de conversas expiradas (+24h)."""
    mock_user.return_value = Usuario(id="admin-uuid", nome="Admin Teste", nivel="ADMIN", ativo=True)
    mock_limpar.return_value = {
        "status": "success",
        "total_encerradas": 5,
        "detalhes_por_conta": {"1": 2, "2": 3},
    }

    response = client.post("/api/central/conversas/limpar-expiradas")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["total_encerradas"] == 5
    assert "5 conversas inativas" in data["message"]
    assert mock_limpar.called


def test_conversas_separa_nome_contato_e_empresa(client):
    """Valida a separação precisa de nome do cliente e empresa para exibição nos cards do painel central."""
    from app.routers.central_atendimento.conversations import _CONVERSAS_CACHE, _resolver_info_por_telefone

    # 1. Teste de resolução direta com dicionário de mapa
    mapa_teste = {
        "99998888": {
            "name": "Maria Silva",
            "company": "Padaria Estrela",
            "display": "Maria Silva (Padaria Estrela)",
        },
        "99997777": {
            "name": "Padaria Estrela",
            "company": "Padaria Estrela",
            "display": "Padaria Estrela",
        },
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
                                "phone_number": "+5534988881111",
                            }
                        },
                        "messages": [{"content": "Olá, tudo bem?"}],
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
