"""Testes unitários isolados para o módulo Financeiro Gerencial (100% mockados, síncronos)."""
import uuid
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.routers.financeiro_gerencial import gerar_dre


def test_gerar_dre_calcula_resultado_liquido():
    admin_mock = MagicMock()
    admin_mock.tenant_id = uuid.uuid4()

    db_mock = MagicMock()
    db_mock.query.return_value.join.return_value.filter.return_value.group_by.return_value.all.return_value = [
        SimpleNamespace(tipo="receita", total=10000.00),
        SimpleNamespace(tipo="imposto", total=1500.00),
        SimpleNamespace(tipo="despesa", total=2500.00),
    ]

    res = gerar_dre(
        data_inicio=date(2026, 12, 1),
        data_fim=date(2026, 12, 31),
        regime="competencia",
        db=db_mock,
        current_user=admin_mock,
    )

    assert res["regime"] == "competencia"
    assert res["resultado_liquido"] == 6000.00
