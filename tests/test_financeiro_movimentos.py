"""Testes unitários síncronos e mockados para Movimentos Bancários, OFX/CSV, Saldos e Transferências."""
import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.services.financeiro.csv_extrato_importer import (
    importar_csv_extrato_para_conta,
    parse_transacoes_csv,
)
from app.services.financeiro.movimentacoes_service import (
    calcular_saldos_contas,
    classificar_movimentacoes_em_lote,
    criar_transferencia_entre_contas,
    excluir_movimentacoes_por_filtro,
)
from app.services.financeiro.ofx_importer import importar_ofx_detalhado
from app.services.financeiro.transferencias_service import (
    parear_transferencia_movimentos,
    sugerir_pares_transferencia,
)


SAMPLE_OFX = b"""OFXHEADER:100
<OFX>
<BANKTRANLIST>
<STMTTRN>
<TRNTYPE>CREDIT
<DTPOSTED>20261204120000
<TRNAMT>1500.00
<FITID>FIT-1001
<MEMO>PIX CLIENTE ALPHA
</STMTTRN>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>20261204120000
<TRNAMT>-120.50
<FITID>FIT-1002
<MEMO>TARIFA ITAU
</STMTTRN>
</BANKTRANLIST>
</OFX>
"""


SAMPLE_CSV = (
    "Data;Histórico;Valor\n"
    "04/12/2026;REPASSE PIX OMIE;2.500,00\n"
    "05/12/2026;PAGAMENTO ENERGIA;-340,75\n"
).encode("utf-8")


def test_ofx_deduplicacao_ignora_fitid_ja_importado():
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [("ofx:FIT-1001",)]

    res = importar_ofx_detalhado(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        conta_bancaria_id=uuid.uuid4(),
        conteudo_bytes=SAMPLE_OFX,
        criado_por="admin@teste.com",
    )

    assert res["importadas"] == 1
    assert res["duplicadas"] == 1
    assert db_mock.add.call_count == 1
    db_mock.commit.assert_called_once()


def test_parse_transacoes_csv_extrai_formato_br():
    itens = parse_transacoes_csv(SAMPLE_CSV, "itau.csv")
    assert len(itens) == 2
    assert itens[0]["data"] == date(2026, 12, 4)
    assert itens[0]["tipo"] == "entrada"
    assert itens[0]["valor"] == Decimal("2500.00")
    assert itens[1]["tipo"] == "saida"
    assert itens[1]["valor"] == Decimal("340.75")


def test_importar_csv_extrato_deduplica_itens_existentes():
    itens = parse_transacoes_csv(SAMPLE_CSV, "cef.csv")
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [
        (itens[0]["identificador_externo"],)
    ]

    res = importar_csv_extrato_para_conta(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        conta_bancaria_id=uuid.uuid4(),
        conteudo_bytes=SAMPLE_CSV,
        filename="cef.csv",
        criado_por="admin@teste.com",
    )

    assert res == {"importadas": 1, "duplicadas": 1}
    assert db_mock.add.call_count == 1


def test_criar_transferencia_entre_contas_gera_par_neutro_dre():
    tenant_id = uuid.uuid4()
    origem_id = uuid.uuid4()
    destino_id = uuid.uuid4()
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [
        SimpleNamespace(id=origem_id, nome="Omie"),
        SimpleNamespace(id=destino_id, nome="Itaú"),
    ]

    res = criar_transferencia_entre_contas(
        db=db_mock,
        tenant_id=tenant_id,
        conta_origem_id=origem_id,
        conta_destino_id=destino_id,
        valor=Decimal("5000.00"),
        data_mov=date(2026, 12, 5),
        descricao="Repasse PIX Omie -> Itaú",
        criado_por="admin@teste.com",
    )

    assert res["valor"] == 5000.0
    assert db_mock.add.call_count == 2
    mov_saida = db_mock.add.call_args_list[0].args[0]
    mov_entrada = db_mock.add.call_args_list[1].args[0]
    assert mov_saida.tipo == "saida"
    assert mov_entrada.tipo == "entrada"
    assert mov_saida.afeta_resultado is False
    assert mov_entrada.afeta_resultado is False
    assert mov_saida.transferencia_grupo_id == mov_entrada.transferencia_grupo_id


def test_criar_transferencia_mesma_conta_lanca_erro():
    conta_id = uuid.uuid4()
    with pytest.raises(ValueError):
        criar_transferencia_entre_contas(
            db=MagicMock(),
            tenant_id=uuid.uuid4(),
            conta_origem_id=conta_id,
            conta_destino_id=conta_id,
            valor=Decimal("100.00"),
            data_mov=date(2026, 12, 5),
            descricao="Inválida",
            criado_por="admin@teste.com",
        )


def test_classificar_movimentacoes_em_lote_atualiza_plano_e_conciliado():
    mov1 = SimpleNamespace(plano_conta_id=None, conciliado=False)
    mov2 = SimpleNamespace(plano_conta_id=None, conciliado=False)
    plano_id = uuid.uuid4()
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [mov1, mov2]

    total = classificar_movimentacoes_em_lote(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        movimentacao_ids=[uuid.uuid4(), uuid.uuid4()],
        plano_conta_id=plano_id,
    )

    assert total == 2
    assert mov1.plano_conta_id == plano_id
    assert mov1.conciliado is True
    assert mov2.plano_conta_id == plano_id
    db_mock.commit.assert_called_once()


def test_calcular_saldos_contas_soma_entradas_e_subtrai_saidas():
    conta_id = uuid.uuid4()
    conta = SimpleNamespace(
        id=conta_id,
        nome="Itaú Principal",
        banco_codigo="341",
        agencia="0001",
        conta="12345-6",
        tipo="corrente",
        saldo_inicial=Decimal("1000.00"),
        ativa=True,
    )
    agg = SimpleNamespace(
        conta_bancaria_id=conta_id,
        entradas=Decimal("2500.00"),
        saidas=Decimal("400.00"),
        pendentes=3,
    )

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.order_by.return_value.all.return_value = [conta]
    (
        db_mock.query.return_value
        .outerjoin.return_value
        .filter.return_value
        .group_by.return_value
        .all.return_value
    ) = [agg]

    res = calcular_saldos_contas(db=db_mock, tenant_id=uuid.uuid4())
    assert len(res) == 1
    assert res[0]["saldo_atual"] == 3100.0
    assert res[0]["pendentes_classificacao"] == 3


def test_excluir_movimentacoes_por_filtro_exige_ao_menos_um_filtro():
    with pytest.raises(ValueError):
        excluir_movimentacoes_por_filtro(db=MagicMock(), tenant_id=uuid.uuid4())


def test_excluir_movimentacoes_por_filtro_executa_delete_em_massa():
    db_mock = MagicMock()
    query_mock = db_mock.query.return_value
    query_mock.filter.return_value = query_mock
    query_mock.delete.return_value = 22023

    excluidas = excluir_movimentacoes_por_filtro(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        conta_bancaria_id=uuid.uuid4(),
    )

    assert excluidas == 22023
    query_mock.delete.assert_called_once_with(synchronize_session=False)
    db_mock.commit.assert_called_once()


def test_parear_transferencia_movimentos_neutraliza_dre():
    conta_omie = uuid.uuid4()
    conta_itau = uuid.uuid4()
    mov_out = SimpleNamespace(
        id=uuid.uuid4(),
        conta_bancaria_id=conta_omie,
        tipo="saida",
        valor=Decimal("3200.00"),
        titulo_id=None,
        transferencia_grupo_id=None,
        afeta_resultado=True,
        plano_conta_id=uuid.uuid4(),
        conciliado=False,
    )
    mov_in = SimpleNamespace(
        id=uuid.uuid4(),
        conta_bancaria_id=conta_itau,
        tipo="entrada",
        valor=Decimal("3200.00"),
        titulo_id=None,
        transferencia_grupo_id=None,
        afeta_resultado=True,
        plano_conta_id=None,
        conciliado=False,
    )
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [mov_out, mov_in]

    res = parear_transferencia_movimentos(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        mov_saida_id=mov_out.id,
        mov_entrada_id=mov_in.id,
    )

    assert res["valor"] == 3200.0
    assert mov_out.afeta_resultado is False
    assert mov_in.afeta_resultado is False
    assert mov_out.plano_conta_id is None
    assert mov_out.conciliado is True
    assert mov_out.transferencia_grupo_id == mov_in.transferencia_grupo_id
    db_mock.commit.assert_called_once()


def test_sugerir_pares_transferencia_encontra_repasse_entre_contas():
    conta_omie = uuid.uuid4()
    conta_itau = uuid.uuid4()
    m_out = SimpleNamespace(
        id=uuid.uuid4(),
        conta_bancaria_id=conta_omie,
        tipo="saida",
        valor=Decimal("1500.00"),
        data_competencia=date(2026, 12, 4),
        descricao="TRANSFERENCIA PIX ITAU",
    )
    m_in = SimpleNamespace(
        id=uuid.uuid4(),
        conta_bancaria_id=conta_itau,
        tipo="entrada",
        valor=Decimal("1500.00"),
        data_competencia=date(2026, 12, 5),
        descricao="PIX RECEBIDO OMIE",
    )
    db_mock = MagicMock()
    (
        db_mock.query.return_value.join.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
    ) = [(m_out, "Omie"), (m_in, "Itaú")]

    pares = sugerir_pares_transferencia(db=db_mock, tenant_id=uuid.uuid4())
    assert len(pares) == 1
    assert pares[0]["valor"] == 1500.0
    assert pares[0]["diferenca_dias"] == 1
