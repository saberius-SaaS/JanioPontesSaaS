"""Testes unitários isolados para consultas de títulos e impressão de NFS-e (100% mockados, síncronos)."""
import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.routers.financeiro_consultas import imprimir_nfse, listar_titulos_consulta


def test_listar_titulos_consulta_calcula_totais_em_aberto_e_pago():
    admin_mock = MagicMock()
    admin_mock.tenant_id = uuid.uuid4()

    cli = SimpleNamespace(id=uuid.uuid4(), cliente="Empresa Alfa", cnpj="12.345.678/0001-99")
    tit_aberto = SimpleNamespace(
        id=uuid.uuid4(),
        numero_documento="FAT-01",
        valor=Decimal("1000.00"),
        data_vencimento=date(2026, 12, 10),
        data_pagamento=None,
        status="aberto",
        codigo_barras=None,
        link_boleto=None,
        pix_copia_cola=None,
    )
    tit_pago = SimpleNamespace(
        id=uuid.uuid4(),
        numero_documento="FAT-02",
        valor=Decimal("2500.00"),
        data_vencimento=date(2026, 11, 10),
        data_pagamento=date(2026, 11, 10),
        status="pago",
        codigo_barras=None,
        link_boleto=None,
        pix_copia_cola=None,
    )

    db_mock = MagicMock()
    q = db_mock.query.return_value.join.return_value.filter.return_value
    q.order_by.return_value.limit.return_value.all.return_value = [
        (tit_aberto, cli),
        (tit_pago, cli),
    ]

    res = listar_titulos_consulta(
        cliente_id=None,
        status="todos",
        q=None,
        limit=100,
        db=db_mock,
        current_user=admin_mock,
    )

    assert res["resumo"]["total_em_aberto"] == 1000.00
    assert res["resumo"]["total_pago"] == 2500.00
    assert res["resumo"]["quantidade"] == 2


def test_imprimir_nfse_sem_url_pdf_gera_espelho_html():
    admin_mock = MagicMock()
    admin_mock.tenant_id = uuid.uuid4()
    nfse_id = uuid.uuid4()

    nf = SimpleNamespace(
        id=nfse_id,
        numero_nfse="20260099",
        rps="99",
        valor=Decimal("1800.00"),
        data_emissao=date(2026, 12, 4),
        status="emitida",
        codigo_nfse_omie="55501",
        url_pdf=None,
    )
    cli = SimpleNamespace(cliente="Empresa Beta", cnpj="98.765.432/0001-10")

    db_mock = MagicMock()
    db_mock.query.return_value.join.return_value.filter.return_value.first.return_value = (nf, cli)

    resp = imprimir_nfse(nfse_id=nfse_id, db=db_mock, current_user=admin_mock)
    assert resp.status_code == 200
    assert "NFS-e Nº 20260099" in resp.body.decode("utf-8")
