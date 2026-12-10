"""Testes unitários síncronos e mockados para Classificação, Alteração e Rateio Financeiro."""
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.models.financeiro_gerencial import FinanceiroMovimentacaoClassificacao
from app.services.financeiro.classificacao_rateio_service import (
    buscar_mapa_classificacoes_movs,
    calcular_status_classificacao,
    salvar_classificacoes_movimentacao,
)


def test_calcular_status_classificacao_todos_os_estados():
    pid = uuid.uuid4()

    neutra = calcular_status_classificacao(False, 500.0, None, [])
    assert neutra["classificacao_status"] == "neutra"
    assert neutra["valor_pendente"] == 0.0

    completa_unica = calcular_status_classificacao(True, 500.0, pid, [])
    assert completa_unica["classificacao_status"] == "completa"
    assert completa_unica["valor_classificado"] == 500.0
    assert completa_unica["valor_pendente"] == 0.0

    parcial = calcular_status_classificacao(True, 1000.0, None, [{"valor": 350.0}])
    assert parcial["classificacao_status"] == "parcial"
    assert parcial["valor_classificado"] == 350.0
    assert parcial["valor_pendente"] == 650.0

    completa_rateio = calcular_status_classificacao(True, 1000.0, None, [{"valor": 350.0}, {"valor": 650.0}])
    assert completa_rateio["classificacao_status"] == "completa"
    assert completa_rateio["valor_pendente"] == 0.0

    pendente = calcular_status_classificacao(True, 200.0, None, [])
    assert pendente["classificacao_status"] == "pendente"
    assert pendente["valor_pendente"] == 200.0


def test_salvar_classificacao_unica_atualiza_plano_conta_id():
    tenant_id = uuid.uuid4()
    mov_id = uuid.uuid4()
    plano_id = uuid.uuid4()
    mov = SimpleNamespace(id=mov_id, tenant_id=tenant_id, valor=Decimal("250.00"), afeta_resultado=True, plano_conta_id=None)

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.side_effect = [
        mov,
        SimpleNamespace(id=plano_id, tenant_id=tenant_id, codigo="4.1", nome="Despesa", aceita_lancamento=True),
    ]

    with patch("app.services.financeiro.classificacao_rateio_service.obter_detalhe_classificacao", return_value={"classificacao_status": "completa"}) as mock_det:
        res = salvar_classificacoes_movimentacao(
            db=db_mock,
            tenant_id=tenant_id,
            mov_id=mov_id,
            itens=[{"plano_conta_id": plano_id, "valor": Decimal("250.00"), "descricao": ""}],
        )

    assert mov.plano_conta_id == plano_id
    db_mock.add.assert_not_called()
    db_mock.commit.assert_called_once()
    mock_det.assert_called_once()
    assert res["classificacao_status"] == "completa"


def test_salvar_rateio_multiplo_e_parcial_cria_itens_e_zera_plano_pai():
    tenant_id = uuid.uuid4()
    mov_id = uuid.uuid4()
    p1 = uuid.uuid4()
    p2 = uuid.uuid4()
    mov = SimpleNamespace(id=mov_id, tenant_id=tenant_id, valor=Decimal("1000.00"), afeta_resultado=True, plano_conta_id=p1)

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.side_effect = [
        mov,
        SimpleNamespace(id=p1, tenant_id=tenant_id, codigo="4.1", nome="Software", aceita_lancamento=True),
        SimpleNamespace(id=p2, tenant_id=tenant_id, codigo="4.2", nome="Viagens", aceita_lancamento=True),
    ]

    with patch("app.services.financeiro.classificacao_rateio_service.obter_detalhe_classificacao", return_value={"classificacao_status": "parcial", "valor_pendente": 300.0}):
        res = salvar_classificacoes_movimentacao(
            db=db_mock,
            tenant_id=tenant_id,
            mov_id=mov_id,
            itens=[
                {"plano_conta_id": p1, "valor": Decimal("200.00"), "descricao": "SaaS"},
                {"plano_conta_id": p2, "valor": Decimal("500.00"), "descricao": "Hotel"},
            ],
        )

    assert mov.plano_conta_id is None
    assert db_mock.add.call_count == 2
    adicionados = [c.args[0] for c in db_mock.add.call_args_list]
    assert all(isinstance(x, FinanceiroMovimentacaoClassificacao) for x in adicionados)
    assert adicionados[0].valor == Decimal("200.00")
    assert adicionados[1].valor == Decimal("500.00")
    db_mock.commit.assert_called_once()
    assert res["classificacao_status"] == "parcial"


def test_salvar_rateio_rejeita_soma_maior_que_total_ou_conta_sintetica():
    tenant_id = uuid.uuid4()
    mov_id = uuid.uuid4()
    p1 = uuid.uuid4()
    mov = SimpleNamespace(id=mov_id, tenant_id=tenant_id, valor=Decimal("100.00"), afeta_resultado=True, plano_conta_id=None)

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.side_effect = [
        mov,
        SimpleNamespace(id=p1, tenant_id=tenant_id, codigo="4.1", nome="Despesa", aceita_lancamento=True),
    ]
    with pytest.raises(ValueError, match="ultrapassa"):
        salvar_classificacoes_movimentacao(
            db=db_mock,
            tenant_id=tenant_id,
            mov_id=mov_id,
            itens=[{"plano_conta_id": p1, "valor": Decimal("150.00"), "descricao": ""}],
        )

    db_mock2 = MagicMock()
    db_mock2.query.return_value.filter.return_value.first.side_effect = [
        mov,
        SimpleNamespace(id=p1, tenant_id=tenant_id, codigo="4", nome="Sintética", aceita_lancamento=False),
    ]
    with pytest.raises(ValueError, match="sintética"):
        salvar_classificacoes_movimentacao(
            db=db_mock2,
            tenant_id=tenant_id,
            mov_id=mov_id,
            itens=[{"plano_conta_id": p1, "valor": Decimal("50.00"), "descricao": ""}],
        )


def test_limpar_classificacao_zera_plano_pai_e_nao_adiciona_itens():
    tenant_id = uuid.uuid4()
    mov_id = uuid.uuid4()
    p1 = uuid.uuid4()
    mov = SimpleNamespace(id=mov_id, tenant_id=tenant_id, valor=Decimal("100.00"), afeta_resultado=True, plano_conta_id=p1)
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = mov

    with patch("app.services.financeiro.classificacao_rateio_service.obter_detalhe_classificacao", return_value={"classificacao_status": "pendente"}):
        res = salvar_classificacoes_movimentacao(db=db_mock, tenant_id=tenant_id, mov_id=mov_id, itens=[])

    assert mov.plano_conta_id is None
    db_mock.add.assert_not_called()
    db_mock.commit.assert_called_once()
    assert res["classificacao_status"] == "pendente"


def test_buscar_mapa_classificacoes_movs_vazio():
    db_mock = MagicMock()
    assert buscar_mapa_classificacoes_movs(db_mock, uuid.uuid4(), []) == {}
    db_mock.query.assert_not_called()
