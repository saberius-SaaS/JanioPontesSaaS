"""Testes unitários isolados para o importador OFX financeiro (100% mockados, síncronos)."""
import uuid
from decimal import Decimal
from unittest.mock import MagicMock

from app.services.financeiro.ofx_importer import importar_ofx_para_conta, parse_transacoes_ofx


SAMPLE_OFX = b"""OFXHEADER:100
<OFX>
<BANKMSGSRSV1>
<STMTTRNRS>
<STMTRS>
<BANKTRANLIST>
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
