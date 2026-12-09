"""Testes unitários síncronos e mockados para Etapa 4: DRE Comparativa, Drill-Down, Fluxo Mensal, Consultas Unificadas e Exportações."""
import uuid
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import pytest

from app.routers.financeiro_relatorios import (
    consultas_unificadas,
    dre_comparativa,
    dre_drilldown,
    visao_consolidada,
)
from app.services.financeiro.consultas_export_service import (
    consultar_lancamentos_unificados,
    exportar_consulta_csv,
    exportar_consulta_pdf,
    exportar_consulta_xlsx,
)
from app.services.financeiro.relatorios_avancados_service import (
    gerar_dre_comparativa_anual,
    obter_atencao_hoje_e_mes,
    obter_dre_drilldown,
)
from app.services.financeiro.relatorios_service import gerar_fluxo_caixa


def test_dre_comparativa_anual_agrupa_jan_a_dez():
    plano_rec = uuid.uuid4()
    plano_desp = uuid.uuid4()
    db_mock = MagicMock()
    (
        db_mock.query.return_value
        .join.return_value
        .filter.return_value
        .all.return_value
    ) = [
        SimpleNamespace(id=plano_rec, codigo="3.1.1", nome="Honorários", tipo="receita", data_ref=date(2026, 1, 15), valor=Decimal("10000.00")),
        SimpleNamespace(id=plano_rec, codigo="3.1.1", nome="Honorários", tipo="receita", data_ref=date(2026, 2, 15), valor=Decimal("12000.00")),
        SimpleNamespace(id=plano_desp, codigo="5.1.1", nome="Energia", tipo="despesa", data_ref=date(2026, 2, 20), valor=Decimal("2000.00")),
    ]
    db_mock.query.return_value.filter.return_value.scalar.return_value = 1

    res = gerar_dre_comparativa_anual(db=db_mock, tenant_id=uuid.uuid4(), ano=2026, regime="competencia")

    assert res["ano"] == 2026
    assert res["nao_classificadas"] == 1
    assert res["resumo_anual"]["receita_bruta"] == 22000.0
    assert res["resumo_anual"]["despesas"] == 2000.0
    assert res["resumo_anual"]["resultado_liquido"] == 20000.0
    assert res["resumo_mensal"]["resultado_liquido"][0] == 10000.0
    assert res["resumo_mensal"]["resultado_liquido"][1] == 10000.0
    assert len(res["linhas"]) == 2


def test_dre_drilldown_retorna_lancamentos_detalhados():
    mov = SimpleNamespace(
        id=uuid.uuid4(),
        data_competencia=date(2026, 12, 5),
        data_caixa=date(2026, 12, 5),
        origem="ofx",
        tipo="saida",
        descricao="CEMIG DISTRIBUICAO",
        valor=Decimal("450.00"),
        conciliado=False,
    )
    db_mock = MagicMock()
    (
        db_mock.query.return_value
        .join.return_value
        .outerjoin.return_value
        .filter.return_value
        .filter.return_value
        .order_by.return_value
        .limit.return_value
        .all.return_value
    ) = [(mov, "Itaú PJ", None)]

    res = obter_dre_drilldown(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        data_inicio=date(2026, 12, 1),
        data_fim=date(2026, 12, 31),
        plano_conta_id=uuid.uuid4(),
    )
    assert res["quantidade"] == 1
    assert res["total"] == 450.0
    assert res["itens"][0]["conta_nome"] == "Itaú PJ"
    assert res["itens"][0]["descricao"] == "CEMIG DISTRIBUICAO"


def test_fluxo_caixa_mensal_agrupa_por_mes():
    db_mock = MagicMock()
    mov = SimpleNamespace(tipo="entrada", valor=Decimal("5000.00"), data_competencia=date(2026, 12, 3), data_caixa=date(2026, 12, 3))
    tit = SimpleNamespace(natureza="pagar", valor=Decimal("1500.00"), data_vencimento=date(2026, 12, 20))
    db_mock.query.return_value.filter.return_value.filter.return_value.all.return_value = [mov]
    db_mock.query.return_value.filter.return_value.all.return_value = [tit]

    with patch("app.services.financeiro.relatorios_service.calcular_saldos_contas", return_value=[{"id": "1", "saldo_atual": 1000.0}]):
        res = gerar_fluxo_caixa(
            db=db_mock,
            tenant_id=uuid.uuid4(),
            data_inicio=date(2026, 12, 1),
            data_fim=date(2026, 12, 31),
            agrupamento="mensal",
        )
    assert res["agrupamento"] == "mensal"
    assert res["dias"][0]["data"] == "2026-12"
    assert res["dias"][0]["realizado_entradas"] == 5000.0
    assert res["dias"][0]["previsto_saidas"] == 1500.0


def test_obter_atencao_hoje_e_mes():
    hoje = date(2026, 12, 9)
    t_venc = SimpleNamespace(natureza="receber", valor=Decimal("800.00"), data_vencimento=date(2026, 12, 5))
    t_prox = SimpleNamespace(natureza="pagar", valor=Decimal("300.00"), data_vencimento=date(2026, 12, 11))
    sync = SimpleNamespace(tipo_sync="movimentos", status="sucesso", executado_em=datetime(2026, 12, 9, 10, 0))

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [t_venc, t_prox]
    db_mock.query.return_value.filter.return_value.order_by.return_value.first.return_value = sync
    db_mock.query.return_value.filter.return_value.scalar.return_value = 2

    with patch("app.services.financeiro.relatorios_avancados_service.hoje_br", return_value=hoje):
        res = obter_atencao_hoje_e_mes(db=db_mock, tenant_id=uuid.uuid4())

    assert res["resumo_mes"]["receber_mes"] == 800.0
    assert res["resumo_mes"]["pagar_mes"] == 300.0
    assert res["atencao_hoje"]["receber_vencidos"]["qtd"] == 1
    assert res["atencao_hoje"]["pagar_proximos_3d"]["qtd"] == 1
    assert res["atencao_hoje"]["webhooks_pendentes"] == 2


def test_consulta_unificada_e_exportacoes():
    mov = SimpleNamespace(
        id=uuid.uuid4(),
        data_competencia=date(2026, 12, 8),
        tipo="entrada",
        afeta_resultado=True,
        conciliado=True,
        descricao="Recebimento Cliente A",
        origem="omie",
        valor=Decimal("2500.00"),
    )
    tit = SimpleNamespace(
        id=uuid.uuid4(),
        data_vencimento=date(2026, 12, 12),
        natureza="pagar",
        fornecedor_nome="Fornecedor X",
        descricao="Aluguel",
        numero_documento="DOC-10",
        valor=Decimal("1000.00"),
        status="aberto",
    )

    db_mock = MagicMock()
    (
        db_mock.query.return_value
        .join.return_value
        .outerjoin.return_value
        .outerjoin.return_value
        .filter.return_value
        .order_by.return_value
        .limit.return_value
        .all.return_value
    ) = [(mov, "Omie CC", "3.1.1", "Honorários", "Cliente A")]
    (
        db_mock.query.return_value
        .outerjoin.return_value
        .outerjoin.return_value
        .outerjoin.return_value
        .filter.return_value
        .order_by.return_value
        .limit.return_value
        .all.return_value
    ) = [(tit, None, "5.2.1", "Aluguel", "Itaú")]

    res = consultar_lancamentos_unificados(db=db_mock, tenant_id=uuid.uuid4())
    assert res["resumo"]["quantidade"] == 2
    assert res["resumo"]["total_entradas"] == 2500.0
    assert res["resumo"]["total_saidas"] == 1000.0
    assert res["resumo"]["saldo_liquido"] == 1500.0

    csv_bytes = exportar_consulta_csv(res)
    assert b"Recebimento Cliente A" in csv_bytes
    assert b"2500.00" in csv_bytes


def test_exportar_consulta_xlsx_e_pdf():
    pytest.importorskip("openpyxl", reason="openpyxl não instalado no ambiente local (Drive)")
    pytest.importorskip("reportlab", reason="reportlab não instalado no ambiente local (Drive)")

    dados = {
        "resumo": {"quantidade": 1, "total_entradas": 1500.0, "total_saidas": 0.0, "saldo_liquido": 1500.0},
        "itens": [
            {
                "id": "1",
                "registro_tipo": "movimentacao",
                "data": "2026-12-08",
                "natureza_tipo": "entrada",
                "parte_nome": "Cliente Teste",
                "plano_label": "3.1 - Honorários",
                "conta_nome": "Omie",
                "descricao": "Mensalidade",
                "documento": "OMIE",
                "valor": 1500.0,
                "status": "conciliado",
            }
        ],
    }
    xlsx_bytes = exportar_consulta_xlsx(dados)
    pdf_bytes = exportar_consulta_pdf(dados)
    assert xlsx_bytes[:2] == b"PK"
    assert pdf_bytes[:4] == b"%PDF"


def test_router_relatorios_avancados_endpoints():
    admin = SimpleNamespace(tenant_id=uuid.uuid4(), email="admin@teste.com")
    db_mock = MagicMock()

    with patch("app.routers.financeiro_relatorios.obter_visao_consolidada", return_value={"saldo_consolidado": 100.0}), \
         patch("app.routers.financeiro_relatorios.obter_atencao_hoje_e_mes", return_value={"atencao_hoje": {}, "resumo_mes": {}}):
        v = visao_consolidada(db=db_mock, current_user=admin)
        assert v["saldo_consolidado"] == 100.0
        assert "atencao_hoje" in v

    with patch("app.routers.financeiro_relatorios.gerar_dre_comparativa_anual", return_value={"ano": 2026}):
        assert dre_comparativa(ano=2026, regime="competencia", db=db_mock, current_user=admin)["ano"] == 2026

    with patch("app.routers.financeiro_relatorios.obter_dre_drilldown", return_value={"quantidade": 0}):
        assert dre_drilldown(data_inicio=date(2026, 12, 1), data_fim=date(2026, 12, 31), db=db_mock, current_user=admin)["quantidade"] == 0

    with patch("app.routers.financeiro_relatorios.consultar_lancamentos_unificados", return_value={"itens": []}):
        assert consultas_unificadas(db=db_mock, current_user=admin)["itens"] == []


def test_importar_extrato_bancario_retorna_json_valido():
    import asyncio
    from app.routers.financeiro_movimentos import importar_extrato_bancario

    admin = SimpleNamespace(tenant_id=uuid.uuid4(), email="admin@teste.com")
    db_mock = MagicMock()
    upload = MagicMock()
    upload.filename = "extrato.ofx"

    async def _read():
        return b"<OFX></OFX>"

    upload.read = _read

    with patch(
        "app.routers.financeiro_movimentos.importar_ofx_detalhado",
        return_value={"importadas": 3, "duplicadas": 1},
    ):
        res = asyncio.run(
            importar_extrato_bancario(
                conta_bancaria_id=uuid.uuid4(),
                plano_conta_id=None,
                arquivo=upload,
                db=db_mock,
                current_user=admin,
            )
        )
    assert res == {"status": "ok", "importadas": 3, "duplicadas": 1}
