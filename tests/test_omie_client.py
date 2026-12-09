"""Testes unitários isolados para OmieClient (100% mockados, síncronos)."""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.services.omie.client import OmieAPIError, OmieClient


def test_omie_client_sem_credenciais_lanca_erro():
    client = OmieClient(app_key="", app_secret="")
    client.app_key = ""
    client.app_secret = ""
    with pytest.raises(OmieAPIError, match="não configuradas"):
        asyncio.run(client.listar_clientes())


def test_omie_client_listar_clientes_sucesso():
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "pagina": 1,
        "total_de_paginas": 1,
        "clientes_cadastro": [{"codigo_cliente_omie": 123, "cnpj_cpf": "12345678000199"}],
    }

    mock_http = AsyncMock()
    mock_http.__aenter__.return_value.post = AsyncMock(return_value=mock_response)

    client = OmieClient(app_key="key_test", app_secret="secret_test")
    with patch("app.services.omie.client.httpx.AsyncClient", return_value=mock_http):
        result = asyncio.run(client.listar_clientes(pagina=1))

    assert result["clientes_cadastro"][0]["codigo_cliente_omie"] == 123


def test_omie_client_erro_faultstring_lanca_omie_api_error():
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"faultstring": "ERROR: Invalid app_key"}

    mock_http = AsyncMock()
    mock_http.__aenter__.return_value.post = AsyncMock(return_value=mock_response)

    client = OmieClient(app_key="bad_key", app_secret="bad_secret")
    with patch("app.services.omie.client.httpx.AsyncClient", return_value=mock_http):
        with pytest.raises(OmieAPIError, match="Invalid app_key"):
            asyncio.run(client.listar_contratos())


def test_omie_client_listar_contas_correntes_e_categorias():
    client = OmieClient(app_key="k", app_secret="s")
    client.call = AsyncMock(return_value={"ListarContasCorrentes": [{"nCodCC": 123}]})

    res_cc = asyncio.run(client.listar_contas_correntes())
    assert res_cc["ListarContasCorrentes"][0]["nCodCC"] == 123
    client.call.assert_awaited_with(
        "geral/contacorrente/",
        "ListarContasCorrentes",
        {"pagina": 1, "registros_por_pagina": 50, "apenas_importado_api": "N"},
    )

    client.call = AsyncMock(return_value={"categoria_cadastro": []})
    asyncio.run(client.listar_categorias())
    client.call.assert_awaited_with(
        "geral/categorias/",
        "ListarCategorias",
        {"pagina": 1, "registros_por_pagina": 100},
    )
