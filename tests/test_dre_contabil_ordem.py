"""Testes de ordenação e hierarquia na DRE Contábil para códigos numéricos sem ponto."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from app.services.financeiro.dre_contabil_service import gerar_dre_contabil


def _mock_query(all_return=None):
    q = MagicMock()
    q.join.return_value = q
    q.filter.return_value = q
    q.group_by.return_value = q
    q.all.return_value = all_return if all_return is not None else []
    return q


def test_dre_contabil_infere_hierarquia_codigos_numericos_sem_ponto():
    tenant_id = uuid4()
    id_40000000 = uuid4()
    id_41100000 = uuid4()
    id_41101001 = uuid4()
    id_41101002 = uuid4()
    id_30000000 = uuid4()
    id_31101001 = uuid4()

    contas = [
        SimpleNamespace(id=id_41101002, codigo="41101002", nome="Desp 2", tipo="despesa", natureza="devedora", conta_pai_id=None, aceita_lancamento=True),
        SimpleNamespace(id=id_41101001, codigo="41101001", nome="Desp 1", tipo="despesa", natureza="devedora", conta_pai_id=None, aceita_lancamento=True),
        SimpleNamespace(id=id_41100000, codigo="41100000", nome="Subgrupo", tipo="despesa", natureza="devedora", conta_pai_id=None, aceita_lancamento=False),
        SimpleNamespace(id=id_40000000, codigo="40000000", nome="Grupo 4", tipo="despesa", natureza="devedora", conta_pai_id=None, aceita_lancamento=False),
        SimpleNamespace(id=id_31101001, codigo="31101001", nome="Receita 1", tipo="receita", natureza="credora", conta_pai_id=None, aceita_lancamento=True),
        SimpleNamespace(id=id_30000000, codigo="30000000", nome="Grupo 3", tipo="receita", natureza="credora", conta_pai_id=None, aceita_lancamento=False),
    ]

    db = MagicMock()
    db.query.side_effect = [
        _mock_query(all_return=contas),
        _mock_query(all_return=[]),
        _mock_query(all_return=[]),
        _mock_query(all_return=[
            (id_31101001, "entrada", Decimal("1000.00")),
            (id_41101001, "saida", Decimal("200.00")),
            (id_41101002, "saida", Decimal("150.00")),
        ]),
        _mock_query(all_return=[]),
    ]

    dre = gerar_dre_contabil(
        db=db,
        tenant_id=tenant_id,
        data_inicio=date(2026, 12, 1),
        data_fim=date(2026, 12, 23),
        regime="competencia",
        ocultar_zeradas=True,
    )

    codigos = [ln["codigo"] for ln in dre["linhas"]]
    assert codigos == ["30000000", "31101001", "40000000", "41100000", "41101001", "41101002"]
    niveis = {ln["codigo"]: ln["nivel"] for ln in dre["linhas"]}
    assert niveis["40000000"] == 0
    assert niveis["41100000"] == 1
    assert niveis["41101001"] == 2
    assert niveis["41101002"] == 2
    assert dre["resumo"]["receita_bruta"] == 1000.0
    assert dre["resumo"]["despesas"] == 0.0
    assert dre["resumo"]["resultado_liquido"] == 1000.0
