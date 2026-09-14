import pytest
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


@patch("app.routers.chatwoot_router.chatwoot_service.get_or_create_contact", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service.get_or_create_conversation", new_callable=AsyncMock)
@patch("app.routers.chatwoot_router.chatwoot_service._request", new_callable=AsyncMock)
def test_rotear_area_sucesso(mock_request, mock_get_conv, mock_get_contact):
    """Testa roteamento bem-sucedido para a área Fiscal."""
    mock_get_contact.return_value = 101
    mock_get_conv.return_value = 501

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
    mock_get_contact.assert_called_once()
    mock_get_conv.assert_called_once()
