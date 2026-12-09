"""Testes unitários síncronos para filtro de saldos bancários e separação de transferências."""
import asyncio
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from app.services.financeiro.csv_extrato_importer import parse_transacoes_csv
from app.services.financeiro.movimentos_classifier_helper import (
    eh_linha_saldo_bancario,
    eh_transferencia_automatica,
    limpar_saldos_e_reclassificar_transferencias,
)
from app.services.financeiro.ofx_importer import parse_transacoes_ofx
from app.services.omie.sync_movimentos import OmieMovimentosSync


def test_eh_linha_saldo_bancario_cobre_variacoes_itau_e_mojibake():
    assert eh_linha_saldo_bancario("SALDO TOTAL DISPONIVEL DIA") is True
    assert eh_linha_saldo_bancario("SALDO TOTAL DISPONÍVEL DIA") is True
    assert eh_linha_saldo_bancario("SALDO TOTAL DISPONÃVEL DIA") is True
    assert eh_linha_saldo_bancario("SALDO ANTERIOR") is True
    assert eh_linha_saldo_bancario("SDO CTA/APL AUTOMATICAS") is True
    assert eh_linha_saldo_bancario("PIX RECEBIDO CLIENTE LTDA") is False
    assert eh_linha_saldo_bancario("PAGAMENTO BOLETO FORNECEDOR") is False


def test_parse_ofx_ignora_saldo_itau_e_marca_transferencia():
    ofx_bytes = (
        "<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKTRANLIST>"
        "<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261205<TRNAMT>15000.00"
        "<FITID>1<MEMO>SALDO TOTAL DISPONÃVEL DIA</STMTTRN>"
        "<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261205<TRNAMT>2500.00"
        "<FITID>2<MEMO>PIX RECEBIDO CLIENTE A</STMTTRN>"
        "<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261205<TRNAMT>-1000.00"
        "<FITID>3<MEMO>TRANSFERENCIA ENTRE CONTAS ITAU</STMTTRN>"
        "</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"
    ).encode("latin-1")

    transacoes = parse_transacoes_ofx(ofx_bytes)
    assert len(transacoes) == 2
    assert transacoes[0]["descricao"] == "PIX RECEBIDO CLIENTE A"
    assert transacoes[0]["afeta_resultado"] is True
    assert transacoes[1]["descricao"] == "TRANSFERENCIA ENTRE CONTAS ITAU"
    assert transacoes[1]["afeta_resultado"] is False


def test_parse_csv_ignora_saldo_itau_e_marca_transferencia():
    csv_bytes = (
        "Data;Historico;Valor\n"
        "05/12/2026;SALDO TOTAL DISPONIVEL DIA;18400,50\n"
        "05/12/2026;RECEBIMENTO HONORARIOS;3200,00\n"
        "05/12/2026;TRANSFERENCIA PARA CONTA ITAU;-3200,00\n"
    ).encode("utf-8")

    transacoes = parse_transacoes_csv(csv_bytes, "itau.csv")
    assert len(transacoes) == 2
    assert transacoes[0]["descricao"] == "RECEBIMENTO HONORARIOS"
    assert transacoes[0]["afeta_resultado"] is True
    assert transacoes[1]["descricao"] == "TRANSFERENCIA PARA CONTA ITAU"
    assert transacoes[1]["afeta_resultado"] is False


def test_omie_sync_marca_transferencias_como_neutras_e_ignora_saldo():
    tenant_id = uuid.uuid4()
    conta_omie = SimpleNamespace(id=uuid.uuid4(), nome="Conta Omie", codigo_conta_omie="123")

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = conta_omie
    db_mock.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
    db_mock.query.return_value.filter.return_value.all.side_effect = [[], []]

    omie_client = MagicMock()
    omie_client.listar_movimentos = AsyncMock(
        return_value={
            "nTotPaginas": 1,
            "movimentos": [
                {
                    "detalhes": {
                        "nCodMovCC": 7001,
                        "nCodCC": 123,
                        "cNatureza": "D",
                        "cGrupo": "TRANSFERENCIA",
                        "nValorMovCC": 500.00,
                        "dDtPagamento": "05/12/2026",
                        "cObs": "Envio para Itau",
                    }
                },
                {
                    "detalhes": {
                        "nCodMovCC": 7002,
                        "nCodCC": 123,
                        "cNatureza": "C",
                        "nValorMovCC": 9999.00,
                        "dDtPagamento": "05/12/2026",
                        "cObs": "SALDO TOTAL DISPONIVEL DIA",
                    }
                },
                {
                    "detalhes": {
                        "nCodMovCC": 7003,
                        "nCodCC": 123,
                        "cNatureza": "C",
                        "nValorMovCC": 800.00,
                        "dDtPagamento": "05/12/2026",
                        "cObs": "Recebimento boleto cliente",
                    }
                },
                {
                    "detalhes": {
                        "nCodMovCC": None,
                        "nCodTitulo": 8999265367,
                        "nCodCC": 123,
                        "cGrupo": "CONTA_A_RECEBER",
                        "cNatureza": "R",
                        "nValorMovCC": None,
                        "dDtPagamento": "05/12/2026",
                        "cNumDocFiscal": "2026000000784",
                    },
                    "resumo": {"nValPago": 800.00},
                },
            ],
        }
    )

    service = OmieMovimentosSync(client=omie_client)
    res = asyncio.run(
        service.sincronizar_movimentos(
            db=db_mock, tenant_id=tenant_id, executado_por="admin@teste.com"
        )
    )

    assert res == {"vinculados": 2, "ignorados": 2}
    mov_transf = db_mock.add.call_args_list[0].args[0]
    mov_receita = db_mock.add.call_args_list[1].args[0]
    assert mov_transf.afeta_resultado is False
    assert mov_transf.conciliado is True
    assert mov_transf.valor == Decimal("500")
    assert mov_receita.afeta_resultado is True


def test_limpar_saldos_e_reclassificar_transferencias():
    tenant_id = uuid.uuid4()
    mov_saldo = SimpleNamespace(
        descricao="SALDO TOTAL DISPONÃVEL DIA",
        afeta_resultado=True,
        titulo_id=None,
        plano_conta_id=None,
        conciliado=False,
    )
    mov_transf = SimpleNamespace(
        descricao="TRANSFERENCIA ENTRE CONTAS ITAU",
        afeta_resultado=True,
        titulo_id=None,
        plano_conta_id=None,
        conciliado=False,
    )
    mov_normal = SimpleNamespace(
        descricao="RECEBIMENTO CLIENTE",
        afeta_resultado=True,
        titulo_id=None,
        plano_conta_id=None,
        conciliado=False,
    )

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [
        mov_saldo,
        mov_transf,
        mov_normal,
    ]

    res = limpar_saldos_e_reclassificar_transferencias(db=db_mock, tenant_id=tenant_id)
    assert res == {"saldos_removidos": 1, "transferencias_marcadas": 1}
    db_mock.delete.assert_called_once_with(mov_saldo)
    assert mov_transf.afeta_resultado is False
    assert mov_transf.conciliado is True
    assert mov_normal.afeta_resultado is True
    assert eh_transferencia_automatica("TRANSFERENCIA ENTRE CONTAS") is True
