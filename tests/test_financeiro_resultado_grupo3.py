"""Testes garantindo que apenas o grupo 3000000 compõe o resultado do mês, meses anteriores e ano."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from app.services.financeiro.relatorios_avancados_service import gerar_dre_comparativa_anual
from app.services.financeiro.relatorios_service import gerar_dre_detalhada


def _mock_query_chain(all_return=None, scalar_return=0):
    q = MagicMock()
    q.join.return_value = q
    q.outerjoin.return_value = q
    q.filter.return_value = q
    q.group_by.return_value = q
    q.order_by.return_value = q
    q.subquery.return_value = MagicMock()
    q.all.return_value = all_return if all_return is not None else []
    q.scalar.return_value = scalar_return
    return q


def test_dre_detalhada_considera_apenas_grupo_3():
    tenant_id = uuid4()
    rows = [
        SimpleNamespace(id=uuid4(), codigo="1010101", nome="Caixa", tipo="receita", total=Decimal("999.00")),
        SimpleNamespace(id=uuid4(), codigo="2010101", nome="Fornecedores", tipo="despesa", total=Decimal("500.00")),
        SimpleNamespace(id=uuid4(), codigo="3010101", nome="Receita Serviços", tipo="receita", total=Decimal("1000.00")),
        SimpleNamespace(id=uuid4(), codigo="3020101", nome="Despesa Aluguel", tipo="despesa", total=Decimal("300.00")),
    ]
    db = MagicMock()
    db.query.side_effect = [
        _mock_query_chain(all_return=rows),
        _mock_query_chain(all_return=[]),
        _mock_query_chain(),
        _mock_query_chain(scalar_return=0),
    ]

    dre = gerar_dre_detalhada(
        db=db,
        tenant_id=tenant_id,
        data_inicio=date(2026, 12, 1),
        data_fim=date(2026, 12, 23),
        regime="competencia",
    )

    assert dre["resumo"]["receita_bruta"] == 1000.0
    assert dre["resumo"]["despesas"] == 300.0
    assert dre["resumo"]["resultado_liquido"] == 700.0
    assert [ln["codigo"] for ln in dre["linhas"]] == ["3010101", "3020101"]


def test_dre_comparativa_anual_considera_apenas_grupo_3():
    tenant_id = uuid4()
    rows = [
        SimpleNamespace(id=uuid4(), codigo="1010101", nome="Banco", tipo="receita", data_ref=date(2026, 1, 10), valor=Decimal("5000.00")),
        SimpleNamespace(id=uuid4(), codigo="3010101", nome="Honorários", tipo="receita", data_ref=date(2026, 1, 15), valor=Decimal("2000.00")),
        SimpleNamespace(id=uuid4(), codigo="3020101", nome="Energia", tipo="despesa", data_ref=date(2026, 2, 5), valor=Decimal("400.00")),
    ]
    db = MagicMock()
    db.query.side_effect = [
        _mock_query_chain(all_return=rows),
        _mock_query_chain(all_return=[]),
        _mock_query_chain(),
        _mock_query_chain(scalar_return=0),
    ]

    dre = gerar_dre_comparativa_anual(
        db=db,
        tenant_id=tenant_id,
        ano=2026,
        regime="competencia",
    )

    assert dre["resumo_mensal"]["resultado_liquido"][0] == 2000.0
    assert dre["resumo_mensal"]["resultado_liquido"][1] == -400.0
    assert dre["resumo_anual"]["receita_bruta"] == 2000.0
    assert dre["resumo_anual"]["despesas"] == 400.0
    assert dre["resumo_anual"]["resultado_liquido"] == 1600.0
    assert [ln["codigo"] for ln in dre["linhas"]] == ["3010101", "3020101"]
