"""Testes unitários isolados para importação de Plano de Contas e edição de Contas Bancárias."""
import uuid
from decimal import Decimal
from unittest.mock import MagicMock

from app.routers.financeiro_gerencial import ContaBancariaUpdate, atualizar_conta_bancaria
from app.services.financeiro.plano_contas_importer import importar_plano_contas


CSV_PLANO = (
    "codigo;tradutor;descricao;tipo;natureza;acumulador\n"
    "1;100;Receitas Operacionais;Sintética;C;\n"
    "1.1;101;Honorários Mensais;Analítica;C;1\n"
    "2;200;Despesas Administrativas;Sintética;D;\n"
    "2.1;201;Energia Elétrica;Analítica;D;2\n"
).encode("utf-8")


def test_importar_plano_contas_csv_cria_e_vincula_hierarquia():
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = []

    res = importar_plano_contas(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        conteudo=CSV_PLANO,
        filename="plano.csv",
    )

    assert res == {"criadas": 4, "atualizadas": 0}
    assert db_mock.add.call_count == 4
    db_mock.commit.assert_called_once()


def test_atualizar_conta_bancaria_altera_saldo_inicial():
    admin_mock = MagicMock()
    admin_mock.tenant_id = uuid.uuid4()
    conta_id = uuid.uuid4()

    conta_mock = MagicMock()
    conta_mock.id = conta_id
    conta_mock.nome = "Itaú Antigo"
    conta_mock.saldo_inicial = Decimal("0.00")

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = conta_mock

    payload = ContaBancariaUpdate(
        nome="Itaú PJ Atualizado",
        banco_codigo="341",
        saldo_inicial=Decimal("15250.75"),
        ativa=True,
    )
    res = atualizar_conta_bancaria(
        conta_id=conta_id,
        payload=payload,
        db=db_mock,
        current_user=admin_mock,
    )

    assert res["nome"] == "Itaú PJ Atualizado"
    assert conta_mock.saldo_inicial == Decimal("15250.75")
    db_mock.commit.assert_called_once()
