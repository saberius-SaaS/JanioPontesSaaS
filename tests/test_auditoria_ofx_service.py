"""Testes unitários para o serviço de Auditoria & Reconciliação OFX."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.services.financeiro.auditoria_ofx_service import diagnosticar_extrato_ofx


def _make_ofx_bytes() -> bytes:
    return (
        "<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS>"
        "<BANKACCTFROM><BANKID>0341<ACCTID>309130</BANKACCTFROM>"
        "<BANKTRANLIST><DTSTART>20261201<DTEND>20261221"
        "<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261221<TRNAMT>100.00<FITID>F1<MEMO>PIX A</STMTTRN>"
        "<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261220<TRNAMT>-50.00<FITID>F2<MEMO>PAG B</STMTTRN>"
        "</BANKTRANLIST>"
        "<LEDGERBAL><BALAMT>1050.00<DTASOF>20261221</LEDGERBAL>"
        "</STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"
    ).encode("utf-8")


def test_diagnosticar_extrato_ofx_identifica_faltante_e_excedente():
    tenant_id = uuid4()
    conta_id = uuid4()
    conta = SimpleNamespace(
        id=conta_id,
        tenant_id=tenant_id,
        nome="Itaú Principal",
        banco="0341",
        agencia="0321",
        numero_conta="309130",
        saldo_inicial=Decimal("1000.00"),
    )
    mov_conciliada = SimpleNamespace(
        id=uuid4(),
        data_competencia=date(2026, 12, 21),
        tipo="entrada",
        valor=Decimal("100.00"),
        descricao="PIX A",
        origem="ofx",
        fitid="F1",
        hash_unico="h1",
    )
    mov_excedente = SimpleNamespace(
        id=uuid4(),
        data_competencia=date(2026, 12, 15),
        tipo="saida",
        valor=Decimal("25.00"),
        descricao="LANCAMENTO DUPLICADO",
        origem="manual",
        fitid=None,
        hash_unico="h2",
    )

    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = conta
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [
        mov_conciliada,
        mov_excedente,
    ]
    db.query.return_value.filter.return_value.filter.return_value.group_by.return_value.all.return_value = [
        ("entrada", Decimal("100.00")),
        ("saida", Decimal("25.00")),
    ]

    with patch(
        "app.services.financeiro.auditoria_ofx_service.verificar_compatibilidade_conta_ofx",
        return_value={"compativel": True},
    ):
        res = diagnosticar_extrato_ofx(db, tenant_id, conta_id, _make_ofx_bytes())

    assert res["resumo"]["conciliados"] == 1
    assert res["resumo"]["faltantes"] == 1
    assert res["resumo"]["excedentes"] == 1
    assert res["faltantes"][0]["fitid"] == "F2"
    assert res["excedentes"][0]["descricao"] == "LANCAMENTO DUPLICADO"
    assert res["saldos"]["saldo_ofx_ledger"] == 1050.0
    assert res["saldos"]["saldo_saas_na_data"] == 1075.0
    assert res["saldos"]["diferenca"] == -25.0
