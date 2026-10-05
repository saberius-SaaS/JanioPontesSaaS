from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_rotear_area_invalida():
    """Testa requisição para área inexistente."""
    response = client.post(
        "/api/chatwoot/rotear-area",
        json={
            "telefone": "+5534999999999",
            "nome": "Cliente Teste",
            "area": "AREA_INEXISTENTE",
            "mensagem_inicial": "Olá"
        }
    )
    assert response.status_code == 400
    assert "é inválida" in response.json()["detail"]


@patch("app.routers.chatwoot_router.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.get_or_create_contact", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.get_or_create_conversation", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service._request", new_callable=AsyncMock)
def test_rotear_area_sucesso(mock_request, mock_get_conv, mock_get_contact, mock_toggle_status, mock_inject_msg):
    """Testa roteamento bem-sucedido para a área Fiscal com mocks completos de rede."""
    mock_get_contact.return_value = 101
    mock_get_conv.return_value = 501
    mock_toggle_status.return_value = True
    mock_inject_msg.return_value = True

    response = client.post(
        "/api/chatwoot/rotear-area",
        json={
            "telefone": "+5534999999999",
            "nome": "Cliente Teste",
            "area": "FISCAL",
            "mensagem_inicial": "Dúvida sobre imposto"
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["area"] == "FISCAL"
    assert data["contact_id"] == 101
    assert data["conversation_id"] == 501
    mock_toggle_status.assert_called()
    mock_inject_msg.assert_called_once()


@patch("app.routers.chatwoot_router.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.get_or_create_contact", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.get_or_create_conversation", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service._request", new_callable=AsyncMock)
def test_rotear_area_campos_alternativos_typebot(mock_request, mock_get_conv, mock_get_contact, mock_toggle_status, mock_inject_msg):
    """Testa roteamento enviando campos no formato alternativo que o Typebot costuma enviar (department / phone)."""
    mock_get_contact.return_value = 102
    mock_get_conv.return_value = 502
    mock_toggle_status.return_value = True
    mock_inject_msg.return_value = True

    response = client.post(
        "/api/chatwoot/rotear-area",
        json={
            "phone": "5534999998888",
            "name": "Cliente Typebot",
            "department": "PESSOAL"
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["area"] == "PESSOAL"
    mock_toggle_status.assert_called()
    mock_inject_msg.assert_called_once()


@patch("app.routers.chatwoot_router.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.get_or_create_contact", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.get_or_create_conversation", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service._request", new_callable=AsyncMock)
def test_rotear_area_sem_telefone_fallback(mock_request, mock_get_conv, mock_get_contact, mock_toggle_status, mock_inject_msg):
    """Testa se a API aceita requisição sem telefone (fallback via conversa recente da Conta 1)."""
    mock_get_contact.return_value = 103
    mock_get_conv.return_value = 503
    mock_toggle_status.return_value = True
    mock_inject_msg.return_value = True
    mock_request.return_value = {
        "data": {
            "payload": [
                {
                    "id": 999,
                    "status": "open",
                    "meta": {"sender": {"phone_number": "+5534997921001"}}
                }
            ]
        }
    }

    response = client.post(
        "/api/chatwoot/rotear-area",
        json={
            "area": "CONTABIL"
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["area"] == "CONTABIL"
    mock_toggle_status.assert_called()
    mock_inject_msg.assert_called_once()


@patch("app.routers.chatwoot_router.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.get_or_create_contact", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.get_or_create_conversation", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.resolve_other_conversations_for_phone", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service._request", new_callable=AsyncMock)
def test_rotear_area_com_acento_e_numero_opcao(mock_request, mock_resolve_other, mock_get_conv, mock_get_contact, mock_toggle_status, mock_inject_msg):
    """Testa se o roteamento aceita 'Contábil' com acento e opção numérica '4'."""
    from app.core.chatwoot_service import chatwoot_service
    chatwoot_service.registrar_ultima_conta_1({
        "conversation_id": 462,
        "phone_number": "+5534999991234",
        "name": "Cliente Contabil Teste"
    })

    mock_get_contact.return_value = 104
    mock_get_conv.return_value = 504
    mock_toggle_status.return_value = True
    mock_inject_msg.return_value = True
    mock_resolve_other.return_value = True

    # Teste 1: com acento "Contábil"
    response = client.post(
        "/api/chatwoot/rotear-area",
        json={
            "area": "Contábil",
            "conversation_id": 462
        }
    )
    assert response.status_code == 200
    assert response.json()["area"] == "CONTABIL"
    assert response.json()["account_id"] == 6

    # Teste 2: com número "4"
    response2 = client.post(
        "/api/chatwoot/rotear-area",
        json={
            "area": "4",
            "conversation_id": 462
        }
    )
    assert response2.status_code == 200
    assert response2.json()["area"] == "CONTABIL"
    assert response2.json()["account_id"] == 6

