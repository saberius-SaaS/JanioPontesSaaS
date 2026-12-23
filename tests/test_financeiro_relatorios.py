"""Testes unitários síncronos e mockados para Relatórios Gerenciais (DRE Detalhada, Fluxo de Caixa, Aging)."""
import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.financeiro.relatorios_service import (
    exportar_dre_csv,
    gerar_aging_inadimplencia,
    gerar_dre_detalhada,
    gerar_fluxo_caixa,
)


def test_gerar_dre_detalhada_calcula_av_e_resultado_liquido():
    db_mock = MagicMock()
    (
        db_mock.query.return_value
        .join.return_value
        .filter.return_value
        .group_by.return_value
        .order_by.return_value
        .all.return_value
    ) = [
        SimpleNamespace(codigo="3.1.1", nome="Honorários Mensais", tipo="receita", total=Decimal("10000.00")),
        SimpleNamespace(codigo="3.2.1", nome="Simples Nacional", tipo="imposto", total=Decimal("1000.00")),
        SimpleNamespace(codigo="3.3.1", nome="Folha e Encargos", tipo="despesa", total=Decimal("4000.00")),
    ]
    db_mock.query.return_value.outerjoin.return_value.filter.return_value.scalar.return_value = 2

    res = gerar_dre_detalhada(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        data_inicio=date(2026, 12, 1),
        data_fim=date(2026, 12, 31),
        regime="competencia",
    )

    assert res["resumo"]["receita_bruta"] == 10000.0
    assert res["resumo"]["resultado_liquido"] == 5000.0
    assert res["nao_classificadas"] == 2
    assert res["linhas"][0]["av_percent"] == 100.0
    assert res["linhas"][2]["av_percent"] == 40.0


def test_exportar_dre_csv_contem_linhas_e_resumo():
    csv_txt = exportar_dre_csv(
        {
            "linhas": [{"codigo": "3.1", "nome": "Honorários", "tipo": "receita", "valor": 5000.0, "av_percent": 100.0}],
            "resumo": {"receita_bruta": 5000.0, "deducoes": 0.0, "receita_liquida": 5000.0, "custos": 0.0, "despesas": 1000.0, "impostos": 0.0, "resultado_liquido": 4000.0},
        }
    )
    assert "3.1;Honorários;receita;5000.00;100.0" in csv_txt
    assert "Resultado Liquido" in csv_txt
    assert "4000.00" in csv_txt


def test_gerar_fluxo_caixa_projeta_saldo_com_previsto():
    db_mock = MagicMock()
    mov = SimpleNamespace(
        tipo="entrada",
        valor=Decimal("2000.00"),
        data_competencia=date(2026, 12, 5),
        data_caixa=date(2026, 12, 5),
    )
    tit_rec = SimpleNamespace(natureza="receber", valor=Decimal("3000.00"), data_vencimento=date(2026, 12, 10))
    tit_pag = SimpleNamespace(natureza="pagar", valor=Decimal("1200.00"), data_vencimento=date(2026, 12, 10))

    db_mock.query.return_value.filter.return_value.filter.return_value.all.return_value = [mov]
    db_mock.query.return_value.filter.return_value.all.return_value = [tit_rec, tit_pag]

    with patch(
        "app.services.financeiro.relatorios_service.calcular_saldos_contas",
        return_value=[{"id": str(uuid.uuid4()), "saldo_atual": 10000.0}],
    ):
        res = gerar_fluxo_caixa(
            db=db_mock,
            tenant_id=uuid.uuid4(),
            data_inicio=date(2026, 12, 1),
            data_fim=date(2026, 12, 31),
        )

    assert res["saldo_atual_base"] == 10000.0
    assert res["totais"]["realizado_entradas"] == 2000.0
    assert res["totais"]["previsto_entradas"] == 3000.0
    assert res["totais"]["previsto_saidas"] == 1200.0
    assert res["totais"]["saldo_final_projetado"] == 11800.0


def test_gerar_aging_inadimplencia_agrupa_por_faixa():
    hoje = date(2026, 12, 7)
    t1 = SimpleNamespace(id=uuid.uuid4(), numero_documento="01", data_vencimento=date(2026, 12, 1), valor=Decimal("500.00"), fornecedor_nome=None)
    t2 = SimpleNamespace(id=uuid.uuid4(), numero_documento="02", data_vencimento=date(2026, 11, 15), valor=Decimal("800.00"), fornecedor_nome=None)
    t3 = SimpleNamespace(id=uuid.uuid4(), numero_documento="03", data_vencimento=date(2026, 10, 20), valor=Decimal("1200.00"), fornecedor_nome=None)
    t4 = SimpleNamespace(id=uuid.uuid4(), numero_documento="04", data_vencimento=date(2026, 9, 1), valor=Decimal("2000.00"), fornecedor_nome=None)

    db_mock = MagicMock()
    db_mock.query.return_value.outerjoin.return_value.filter.return_value.order_by.return_value.all.return_value = [
        (t1, "Cli A"),
        (t2, "Cli B"),
        (t3, "Cli C"),
        (t4, "Cli D"),
    ]

    res = gerar_aging_inadimplencia(db=db_mock, tenant_id=uuid.uuid4(), data_referencia=hoje)
    assert res["total_vencido"] == 4500.0
    assert res["faixas"]["1_15"] == 500.0
    assert res["faixas"]["16_30"] == 800.0
    assert res["faixas"]["31_60"] == 1200.0
    assert res["faixas"]["mais_60"] == 2000.0
