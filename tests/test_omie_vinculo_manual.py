"""Testes unitários síncronos e mockados para vínculo Omie (zeros à esquerda, diagnóstico e vínculo manual)."""
import asyncio
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.omie.sync_service import OmieSyncService, variantes_documento


def test_variantes_documento_preenche_zeros_a_esquerda():
    vars_cnpj = variantes_documento("1234567800019")
    assert "01234567800019" in vars_cnpj
    vars_cpf = variantes_documento("1234567890")
    assert "01234567890" in vars_cpf


def test_vincular_clientes_casa_cnpj_sem_zero_a_esquerda():
    tenant_id = uuid.uuid4()
    cli = SimpleNamespace(id=uuid.uuid4(), cnpj="1234567800019")  # 13 dígitos no SaaS
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [cli]
    db_mock.query.return_value.filter.return_value.first.return_value = None

    omie_client = MagicMock()
    omie_client.listar_clientes = AsyncMock(
        return_value={
            "total_de_paginas": 1,
            "clientes_cadastro": [
                {"codigo_cliente_omie": "9001", "cnpj_cpf": "01.234.567/8000-19"}
            ],
        }
    )

    service = OmieSyncService(client=omie_client)
    res = asyncio.run(
        service.vincular_clientes_por_documento(
            db=db_mock, tenant_id=tenant_id, executado_por="admin@teste.com"
        )
    )
    assert res == {"vinculados": 1, "ignorados": 0}


def test_listar_nao_vinculados_filtra_inativos_e_ja_vinculados():
    tenant_id = uuid.uuid4()
    cli_saas = SimpleNamespace(id=uuid.uuid4(), cliente="Empresa SaaS", cnpj="11.111.111/0001-11")
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [("100",)]
    db_mock.query.return_value.filter.return_value.order_by.return_value.all.return_value = [cli_saas]

    omie_client = MagicMock()
    omie_client.listar_clientes = AsyncMock(
        return_value={
            "total_de_paginas": 1,
            "clientes_cadastro": [
                {"codigo_cliente_omie": "100", "razao_social": "Já Vinculado", "cnpj_cpf": "111", "inativo": "N"},
                {"codigo_cliente_omie": "200", "razao_social": "Inativo Omie", "cnpj_cpf": "222", "inativo": "S"},
                {"codigo_cliente_omie": "300", "razao_social": "Ativo Pendente", "cnpj_cpf": "333", "inativo": "N"},
            ],
        }
    )

    service = OmieSyncService(client=omie_client)
    res = asyncio.run(service.listar_nao_vinculados(db=db_mock, tenant_id=tenant_id))
    assert len(res["nao_vinculados"]) == 1
    assert res["nao_vinculados"][0]["codigo_cliente_omie"] == "300"
    assert len(res["clientes_saas"]) == 1


def test_vincular_cliente_manual_exige_cliente_existente():
    tenant_id = uuid.uuid4()
    cli_id = uuid.uuid4()
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.side_effect = [
        SimpleNamespace(id=cli_id),  # Cliente encontrado
        None,  # Vínculo ainda não existe
    ]

    service = OmieSyncService(client=MagicMock())
    res = service.vincular_cliente_manual(
        db=db_mock,
        tenant_id=tenant_id,
        codigo_cliente_omie="300",
        cnpj_cpf="33.333.333/0001-33",
        cliente_id=cli_id,
    )
    assert res == {"cliente_id": str(cli_id), "codigo_cliente_omie": "300"}
    db_mock.add.assert_called_once()
    db_mock.commit.assert_called_once()


def test_vincular_cliente_manual_rejeita_cliente_inexistente():
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = None
    service = OmieSyncService(client=MagicMock())

    with pytest.raises(ValueError):
        service.vincular_cliente_manual(
            db=db_mock,
            tenant_id=uuid.uuid4(),
            codigo_cliente_omie="300",
            cnpj_cpf="",
            cliente_id=uuid.uuid4(),
        )
