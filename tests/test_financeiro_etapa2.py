"""Testes unitários síncronos e mockados para Etapa 2: De-Para Omie, Conciliação Automática e Importador Legado."""
import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from fastapi import HTTPException
import pytest

from app.routers.financeiro_depara import DeParaOmieCreate, salvar_depara_omie, validar_conta_analitica
from app.services.financeiro.conciliacao_service import (
    executar_conciliacao_automatica,
    sugerir_conciliacoes_movimentos,
)
from app.services.financeiro.legado_importer import (
    importar_movimentacoes_legado,
    importar_titulos_legado,
)


def test_validar_conta_analitica_bloqueia_conta_sintetica():
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = SimpleNamespace(
        id=uuid.uuid4(), codigo="3.1", nome="Despesas Gerais", aceita_lancamento=False
    )
    with pytest.raises(HTTPException) as exc:
        validar_conta_analitica(db_mock, uuid.uuid4(), uuid.uuid4())
    assert exc.value.status_code == 400
    assert "sintética" in exc.value.detail


def test_salvar_depara_omie_cria_mapeamento_valido():
    tenant_id = uuid.uuid4()
    plano_id = uuid.uuid4()
    admin_mock = SimpleNamespace(tenant_id=tenant_id)
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.side_effect = [
        SimpleNamespace(id=plano_id, codigo="1.1.01", nome="Honorários", aceita_lancamento=True),
        None,
    ]

    res = salvar_depara_omie(
        payload=DeParaOmieCreate(
            codigo_categoria_omie="1.01.01",
            nome_categoria_omie="Serviços Contábeis",
            plano_conta_id=plano_id,
        ),
        db=db_mock,
        current_user=admin_mock,
    )
    assert res["codigo_categoria_omie"] == "1.01.01"
    db_mock.add.assert_called_once()
    db_mock.commit.assert_called_once()


def test_sugerir_e_executar_conciliacao_automatica():
    tenant_id = uuid.uuid4()
    mov_id = uuid.uuid4()
    tit_id = uuid.uuid4()

    mov = SimpleNamespace(
        id=mov_id,
        tipo="saida",
        valor=Decimal("420.00"),
        data_caixa=date(2026, 3, 10),
        data_competencia=date(2026, 3, 10),
        descricao="PAG BOLETO CEMIG ENERGIA",
    )
    tit = SimpleNamespace(
        id=tit_id,
        natureza="pagar",
        valor=Decimal("420.00"),
        data_vencimento=date(2026, 3, 10),
        fornecedor_nome="CEMIG",
        descricao="Conta de luz",
        numero_documento="NF-900",
    )

    db_mock = MagicMock()
    db_mock.query.return_value.join.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [
        (mov, "Itaú")
    ]
    db_mock.query.return_value.outerjoin.return_value.outerjoin.return_value.filter.return_value.all.return_value = [
        (tit, None, "3.1.05", "Energia")
    ]

    sugs = sugerir_conciliacoes_movimentos(db=db_mock, tenant_id=tenant_id)
    assert len(sugs) == 1
    assert sugs[0]["score"] == 100

    with patch("app.services.financeiro.conciliacao_service.conciliar_movimento_com_titulo") as mock_conc:
        res = executar_conciliacao_automatica(db=db_mock, tenant_id=tenant_id, score_minimo=85)
    assert res == {"conciliadas": 1}
    mock_conc.assert_called_once_with(
        db=db_mock, tenant_id=tenant_id, mov_id=mov_id, titulo_id=tit_id
    )


def test_importar_titulos_legado_dry_run_nao_persiste_e_filtra_corte():
    csv_bytes = (
        "natureza;fornecedor;vencimento;valor;status;plano_codigo\n"
        "pagar;CEMIG;2026-02-10;350.00;aberto;3.1.05\n"
        "pagar;VIVO;2025-11-10;190.00;pago;3.1.06\n"
    ).encode("utf-8")

    plano_id = uuid.uuid4()
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.side_effect = [
        [SimpleNamespace(id=plano_id, codigo="3.1.05", tradutor=None)],
        [],
        [],
    ]

    res = importar_titulos_legado(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        conteudo_bytes=csv_bytes,
        filename="titulos.csv",
        dry_run=True,
    )
    assert res["dry_run"] is True
    assert res["novos"] == 1
    assert res["ignorados_corte"] == 1
    db_mock.add.assert_not_called()
    db_mock.commit.assert_not_called()


def test_importar_titulos_legado_filtra_empresa_pj_e_exclui_pf():
    csv_bytes = (
        "empresa;natureza;fornecedor;vencimento;valor;status;plano_codigo\n"
        "PJ_CONTABIL;pagar;CEMIG;2026-02-10;350.00;aberto;3.1.05\n"
        "PF_JANIO;pagar;SUPERMERCADO;2026-02-12;500.00;aberto;3.1.05\n"
    ).encode("utf-8")

    plano_id = uuid.uuid4()
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.side_effect = [
        [SimpleNamespace(id=plano_id, codigo="3.1.05", tradutor=None)],
        [],
        [],
    ]

    res = importar_titulos_legado(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        conteudo_bytes=csv_bytes,
        filename="titulos.csv",
        dry_run=True,
        empresa_filtro="PJ_CONTABIL",
    )
    assert res["novos"] == 1
    assert res["ignorados_outra_empresa"] == 1
    assert res["empresas_detectadas"] == {"PJ_CONTABIL": 1, "PF_JANIO": 1}


def test_importar_movimentacoes_legado_executa_gravacao():
    csv_bytes = (
        "id;data;tipo;valor;descricao;plano_codigo\n"
        "M1;2026-04-05;saida;180.50;TARIFA BANCO;3.2.01\n"
    ).encode("utf-8")

    plano_id = uuid.uuid4()
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.side_effect = [
        [SimpleNamespace(id=plano_id, codigo="3.2.01", tradutor=None)],
        [],
        [],
    ]

    res = importar_movimentacoes_legado(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        conta_bancaria_id=uuid.uuid4(),
        conteudo_bytes=csv_bytes,
        filename="movs.csv",
        criado_por="admin@teste.com",
        dry_run=False,
    )
    assert res["dry_run"] is False
    assert res["novos"] == 1
    db_mock.add.assert_called_once()
    db_mock.commit.assert_called_once()
