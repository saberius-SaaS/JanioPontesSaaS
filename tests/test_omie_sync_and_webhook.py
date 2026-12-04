"""Testes unitários isolados para OmieSyncService e webhook Omie (100% mockados, síncronos)."""
import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock

from app.services.omie.sync_service import OmieSyncService, normalizar_documento


def test_normalizar_documento_remove_pontuacao():
    assert normalizar_documento("12.345.678/0001-99") == "12345678000199"
    assert normalizar_documento("123.456.789-00") == "12345678900"
    assert normalizar_documento(None) == ""


def test_vincular_clientes_por_documento_cria_vinculo():
    tenant_id = uuid.uuid4()
    cliente_id = uuid.uuid4()

    cliente_mock = MagicMock(spec=["id", "cnpj"])
    cliente_mock.id = cliente_id
    cliente_mock.cnpj = "12.345.678/0001-99"

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [cliente_mock]
    db_mock.query.return_value.filter.return_value.first.return_value = None

    omie_client_mock = MagicMock()
    omie_client_mock.listar_clientes = AsyncMock(
        return_value={
            "pagina": 1,
            "total_de_paginas": 1,
            "clientes_cadastro": [
                {"codigo_cliente_omie": 98765, "cnpj_cpf": "12345678000199"},
                {"codigo_cliente_omie": 11111, "cnpj_cpf": "99999999000100"},
            ],
        }
    )

    service = OmieSyncService(client=omie_client_mock)
    resumo = asyncio.run(service.vincular_clientes_por_documento(db_mock, tenant_id))

    assert resumo == {"vinculados": 1, "ignorados": 1}
    assert db_mock.add.call_count == 2
    db_mock.commit.assert_called_once()
