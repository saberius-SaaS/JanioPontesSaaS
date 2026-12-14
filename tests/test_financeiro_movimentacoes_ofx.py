"""Testes unitários isolados para o importador OFX financeiro (100% mockados, síncronos)."""
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest

from app.services.financeiro.ofx_importer import (
    extrair_metadados_ofx,
    identificar_conta_por_ofx,
    importar_ofx_detalhado,
    importar_ofx_para_conta,
    parse_transacoes_ofx,
)


SAMPLE_OFX = b"""OFXHEADER:100
<OFX>
<BANKMSGSRSV1>
<STMTTRNRS>
<STMTRS>
<BANKACCTFROM>
<BANKID>0341
<BRANCHID>0001
<ACCTID>12345-6
</BANKACCTFROM>
<BANKTRANLIST>
<DTSTART>20261201
<DTEND>20261205
<STMTTRN>
<TRNTYPE>CREDIT
<DTPOSTED>20261204120000
<TRNAMT>2500.50
<FITID>1001
<MEMO>PIX CLIENTE ABC
</STMTTRN>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>20261204120000
<TRNAMT>-350.00
<FITID>1002
<MEMO>TARIFA BANCARIA ITAU
</STMTTRN>
</BANKTRANLIST>
<LEDGERBAL>
<BALAMT>18450.25
<DTASOF>20261205
</LEDGERBAL>
</STMTRS>
</STMTTRNRS>
</BANKMSGSRSV1>
</OFX>
"""


def test_parse_transacoes_ofx_extrai_entradas_e_saidas():
    itens = parse_transacoes_ofx(SAMPLE_OFX)
    assert len(itens) == 2
    assert itens[0]["tipo"] == "entrada"
    assert itens[0]["valor"] == Decimal("2500.50")
    assert itens[0]["descricao"] == "PIX CLIENTE ABC"
    assert itens[1]["tipo"] == "saida"
    assert itens[1]["valor"] == Decimal("350.00")


def test_extrair_metadados_ofx_e_identificar_conta():
    meta = extrair_metadados_ofx(SAMPLE_OFX)
    assert meta["bank_id"] == "0341"
    assert meta["acct_id"] == "12345-6"
    assert meta["ledger_bal"] == 18450.25

    conta_cef = SimpleNamespace(id=uuid.uuid4(), nome="CEF", banco_codigo="104", conta="99999-0")
    conta_itau = SimpleNamespace(id=uuid.uuid4(), nome="Itaú", banco_codigo="341", conta="12345-6")
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [conta_cef, conta_itau]

    detectada = identificar_conta_por_ofx(db=db_mock, tenant_id=uuid.uuid4(), metadados=meta)
    assert detectada is conta_itau


def test_importar_ofx_detalhado_bloqueia_banco_incompativel():
    conta_cef = SimpleNamespace(id=uuid.uuid4(), nome="CEF Principal", banco_codigo="104", conta="99999-0")
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = conta_cef

    with pytest.raises(ValueError, match="incompatível"):
        importar_ofx_detalhado(
            db=db_mock,
            tenant_id=uuid.uuid4(),
            conta_bancaria_id=conta_cef.id,
            conteudo_bytes=SAMPLE_OFX,
            criado_por="admin@teste.com",
        )


def test_importar_ofx_para_conta_persiste_movimentacoes():
    db_mock = MagicMock()
    total = importar_ofx_para_conta(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        conta_bancaria_id=uuid.uuid4(),
        conteudo_bytes=SAMPLE_OFX,
        criado_por="admin@teste.com",
    )
    assert total == 2
    assert db_mock.add.call_count == 2
    db_mock.commit.assert_called_once()


def test_calcular_duplicadas_ofx_nao_bloqueia_colisao_fitid_itau():
    from datetime import date
    from app.services.financeiro.ofx_importer import calcular_duplicadas_ofx

    txs = parse_transacoes_ofx(SAMPLE_OFX)
    # Simula banco já contendo um lançamento antigo com o mesmo FITID '1001', mas de outro valor/descrição
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.side_effect = [
        [("ofx:1001", date(2026, 12, 4), "entrada", Decimal("999.00"))],
        [(date(2026, 12, 4), "entrada", Decimal("999.00"), "OUTRO LANCAMENTO")],
    ]
    novas, duplicadas = calcular_duplicadas_ofx(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        conta_bancaria_id=uuid.uuid4(),
        transacoes=txs,
    )
    assert len(novas) == 2
    assert duplicadas == 0


def test_calcular_saldos_contas_respeita_saldo_inicial_data():
    from datetime import date
    from app.services.financeiro.movimentacoes_service import calcular_saldos_contas

    conta_id = uuid.uuid4()
    conta = SimpleNamespace(
        id=conta_id,
        nome="Itaú Principal",
        banco_codigo="341",
        agencia="0001",
        conta="30913-0",
        tipo="corrente",
        saldo_inicial=Decimal("4735.51"),
        saldo_inicial_data=date(2026, 12, 1),
        ativa=True,
    )
    agg_total = SimpleNamespace(
        conta_bancaria_id=conta_id,
        entradas=Decimal("200000.00"),
        saidas=Decimal("100000.00"),
        pendentes=0,
    )
    agg_pos_data = SimpleNamespace(
        entradas=Decimal("149493.44"),
        saidas=Decimal("158742.04"),
    )

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.order_by.return_value.all.return_value = [conta]
    (
        db_mock.query.return_value
        .outerjoin.return_value
        .filter.return_value
        .group_by.return_value
        .all.return_value
    ) = [agg_total]
    db_mock.query.return_value.filter.return_value.first.return_value = agg_pos_data

    res = calcular_saldos_contas(db=db_mock, tenant_id=uuid.uuid4())
    assert len(res) == 1
    assert res[0]["saldo_atual"] == -4513.09
