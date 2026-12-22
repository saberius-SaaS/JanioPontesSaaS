"""Testes unitários isolados para análise de comportamento do negócio (zero network calls)."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from app.services.financeiro.comportamento_service import gerar_analise_comportamento


def _mock_db(contratos, clientes, titulos, movimentos=None):
    db = MagicMock()

    def query_side_effect(*args):
        q = MagicMock()
        target = args[0] if args else None
        name = getattr(target, "__name__", "")
        if name == "FinanceiroContrato":
            q.filter.return_value.all.return_value = contratos
        elif name == "FinanceiroTitulo":
            q.filter.return_value.all.return_value = titulos
        elif name == "FinanceiroMovimentacao":
            q.filter.return_value.all.return_value = movimentos or []
        else:
            q.filter.return_value.all.return_value = clientes
        return q

    db.query.side_effect = query_side_effect
    return db


def test_gerar_analise_comportamento_completo():
    tenant_id = uuid4()
    c1_id = uuid4()
    c2_id = uuid4()

    contratos = [
        SimpleNamespace(
            id=uuid4(),
            tenant_id=tenant_id,
            cliente_id=c1_id,
            valor_mensal=Decimal("1000.00"),
            status="ativo",
            vigencia_inicio=date(2024, 1, 10),
            vigencia_fim=None,
        ),
        SimpleNamespace(
            id=uuid4(),
            tenant_id=tenant_id,
            cliente_id=c2_id,
            valor_mensal=Decimal("500.00"),
            status="encerrado",
            vigencia_inicio=date(2025, 2, 1),
            vigencia_fim=date(2026, 6, 30),
        ),
    ]
    clientes = [
        SimpleNamespace(id=c1_id, cliente="Empresa Alfa Ltda", regime="SIMPLES"),
        SimpleNamespace(id=c2_id, cliente="Empresa Beta ME", regime="LUCRO PRESUMIDO"),
    ]
    titulos = [
        SimpleNamespace(
            tenant_id=tenant_id,
            natureza="receber",
            cliente_id=c1_id,
            valor=Decimal("1000.00"),
            valor_pago=Decimal("1000.00"),
            data_vencimento=date(2026, 12, 10),
            data_pagamento=date(2026, 12, 10),
            status="pago",
        ),
        SimpleNamespace(
            tenant_id=tenant_id,
            natureza="receber",
            cliente_id=c1_id,
            valor=Decimal("1000.00"),
            valor_pago=None,
            data_vencimento=date(2026, 11, 10),
            data_pagamento=None,
            status="aberto",
        ),
    ]

    movimentos = [
        SimpleNamespace(
            tenant_id=tenant_id,
            tipo="entrada",
            afeta_resultado=True,
            valor=Decimal("1500.00"),
            data_caixa=date(2026, 12, 10),
            data_competencia=date(2026, 12, 1),
        )
    ]

    db = _mock_db(contratos, clientes, titulos, movimentos)
    res = gerar_analise_comportamento(db=db, tenant_id=tenant_id, meses_evolucao=12, anos_mapa=3)

    assert "kpis" in res
    assert res["kpis"]["faturamento_realizado"] == 1500.0
    assert "evolucao_mensal" in res and len(res["evolucao_mensal"]) == 12
    assert "mapa_anual" in res and len(res["mapa_anual"]) == 3
    assert "waterfall_mrr" in res
    assert "cohorts" in res
    assert "curva_abc" in res
    assert "saude_contratos" in res
    assert res["curva_abc"]["total_clientes_ativos"] == 1
    assert res["curva_abc"]["top5_pct"] == 100.0
    assert len(res["saude_contratos"]) == 1
    assert res["saude_contratos"][0]["cliente_nome"] == "Empresa Alfa Ltda"
