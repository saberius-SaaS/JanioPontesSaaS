"""Testes unitários síncronos e mockados para Contas a Pagar/Receber, Contratos e Conciliação."""
import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.services.financeiro.titulos_contratos_service import (
    baixar_titulo_gerencial,
    conciliar_movimento_com_titulo,
    gerar_titulo_de_contrato,
    listar_titulos_gerenciais,
)


def test_baixar_titulo_a_pagar_gera_saida_conciliada():
    titulo = SimpleNamespace(
        id=uuid.uuid4(),
        natureza="pagar",
        origem="manual",
        cliente_id=None,
        fornecedor_nome="CEMIG",
        plano_conta_id=uuid.uuid4(),
        conta_bancaria_id=None,
        numero_documento="FAT-99",
        descricao="Energia elétrica",
        valor=Decimal("450.00"),
        valor_pago=None,
        data_vencimento=date(2026, 12, 10),
        data_pagamento=None,
        status="aberto",
        atualizado_em=None,
    )
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = titulo
    conta_id = uuid.uuid4()

    res = baixar_titulo_gerencial(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        titulo_id=titulo.id,
        data_pagamento=date(2026, 12, 7),
        valor_pago=Decimal("450.00"),
        conta_bancaria_id=conta_id,
        criado_por="admin@teste.com",
    )

    assert res.status == "pago"
    assert res.valor_pago == Decimal("450.00")
    assert db_mock.add.call_count == 1
    mov = db_mock.add.call_args.args[0]
    assert mov.tipo == "saida"
    assert mov.conciliado is True
    assert mov.titulo_id == titulo.id


def test_conciliar_movimento_com_titulo_baixa_titulo():
    plano_id = uuid.uuid4()
    conta_id = uuid.uuid4()
    mov = SimpleNamespace(
        id=uuid.uuid4(),
        conta_bancaria_id=conta_id,
        plano_conta_id=None,
        cliente_id=None,
        titulo_id=None,
        valor=Decimal("1200.00"),
        data_competencia=date(2026, 12, 5),
        data_caixa=date(2026, 12, 5),
        afeta_resultado=True,
        conciliado=False,
    )
    titulo = SimpleNamespace(
        id=uuid.uuid4(),
        cliente_id=uuid.uuid4(),
        plano_conta_id=plano_id,
        conta_bancaria_id=None,
        status="aberto",
        data_pagamento=None,
        valor_pago=None,
        atualizado_em=None,
    )
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.side_effect = [mov, titulo]

    res = conciliar_movimento_com_titulo(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        mov_id=mov.id,
        titulo_id=titulo.id,
    )

    assert res["status"] == "conciliado"
    assert mov.conciliado is True
    assert mov.plano_conta_id == plano_id
    assert titulo.status == "pago"
    assert titulo.valor_pago == Decimal("1200.00")


def test_conciliar_rejeita_transferencia_entre_contas():
    mov = SimpleNamespace(id=uuid.uuid4(), afeta_resultado=False)
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = mov

    with pytest.raises(ValueError):
        conciliar_movimento_com_titulo(
            db=db_mock,
            tenant_id=uuid.uuid4(),
            mov_id=mov.id,
            titulo_id=uuid.uuid4(),
        )


def test_gerar_titulo_de_contrato_cria_titulo_receber():
    contrato = SimpleNamespace(
        id=uuid.uuid4(),
        cliente_id=uuid.uuid4(),
        origem="itau",
        numero_contrato="2026/10",
        descricao="Honorários Mensais",
        plano_conta_id=uuid.uuid4(),
        valor_mensal=Decimal("1800.00"),
    )
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = contrato

    t = gerar_titulo_de_contrato(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        contrato_id=contrato.id,
        data_vencimento=date(2026, 12, 10),
    )

    assert t.natureza == "receber"
    assert t.origem == "itau"
    assert t.valor == Decimal("1800.00")
    assert t.status == "aberto"
    db_mock.add.assert_called_once()
    db_mock.commit.assert_called_once()


def test_listar_titulos_gerenciais_separa_totais_receber_e_pagar():
    t_rec = SimpleNamespace(
        id=uuid.uuid4(),
        natureza="receber",
        origem="omie",
        cliente_id=uuid.uuid4(),
        fornecedor_nome=None,
        plano_conta_id=None,
        numero_documento="001",
        descricao="Honorário",
        parcela=None,
        valor=Decimal("2000.00"),
        valor_pago=None,
        data_vencimento=date(2026, 12, 10),
        data_pagamento=None,
        status="aberto",
    )
    t_pag = SimpleNamespace(
        id=uuid.uuid4(),
        natureza="pagar",
        origem="manual",
        cliente_id=None,
        fornecedor_nome="Aluguel",
        plano_conta_id=None,
        numero_documento="ALUG-12",
        descricao="Aluguel Sala",
        parcela=None,
        valor=Decimal("1500.00"),
        valor_pago=None,
        data_vencimento=date(2026, 12, 10),
        data_pagamento=None,
        status="vencido",
    )
    db_mock = MagicMock()
    (
        db_mock.query.return_value
        .outerjoin.return_value
        .outerjoin.return_value
        .filter.return_value
        .order_by.return_value
        .limit.return_value
        .all.return_value
    ) = [(t_rec, "Empresa A", None, None), (t_pag, None, "4.1.1", "Aluguel")]

    res = listar_titulos_gerenciais(db=db_mock, tenant_id=uuid.uuid4())
    assert res["resumo"]["total_receber_aberto"] == 2000.0
    assert res["resumo"]["total_pagar_aberto"] == 1500.0
    assert len(res["itens"]) == 2
