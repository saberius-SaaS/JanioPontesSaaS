"""
Testes unitários síncronos da Prévia Validada EFD-Contribuições / SPED / Contábil (Fase D).
Zero requisições HTTP reais e execução < 0.50s por teste.
"""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from app.services.dominio.sped_previa_service import montar_previa_sped


def _fake_db(vinculo, resumos, saldos):
    db = MagicMock()
    res_vinculo = MagicMock()
    res_vinculo.scalar_one_or_none.return_value = vinculo

    res_resumos = MagicMock()
    res_resumos.scalars.return_value.all.return_value = resumos

    res_saldos = MagicMock()
    res_saldos.scalars.return_value.all.return_value = saldos

    db.execute.side_effect = [res_vinculo, res_resumos, res_saldos] if vinculo is not None else [res_vinculo]
    return db


def test_sped_previa_pronto_conciliado():
    vinculo = SimpleNamespace(codi_emp=10, regime_dominio="LUCRO PRESUMIDO")
    resumos = [
        SimpleNamespace(
            tipo_op="SAIDA",
            valor_contabil=Decimal("10000.00"),
            cfop="5102",
            cst_csosn="01",
            valor_pis=Decimal("65.00"),
            valor_cofins=Decimal("300.00"),
        )
    ]
    saldos = [
        SimpleNamespace(
            grupo_canonico="RECEITA_BRUTA",
            nome_conta="Receita de Vendas",
            debitos=Decimal("0.00"),
            creditos=Decimal("10000.00"),
            saldo_atual=Decimal("10000.00"),
        ),
        SimpleNamespace(
            grupo_canonico="CAIXA_EQUIVALENTES",
            nome_conta="Caixa Geral",
            debitos=Decimal("5000.00"),
            creditos=Decimal("2000.00"),
            saldo_atual=Decimal("3000.00"),
        ),
    ]
    db = _fake_db(vinculo, resumos, saldos)

    res = montar_previa_sped(db, uuid4(), uuid4(), "2026-11")

    assert res["status"] == "PRONTO"
    assert res["possui_dados"] is True
    assert res["divergencias"] == []
    assert res["memoria"]["receita_fiscal"] == 10000.0
    assert res["memoria"]["receita_contabil"] == 10000.0


def test_sped_previa_detecta_divergencias():
    vinculo = SimpleNamespace(codi_emp=20, regime_dominio="LUCRO PRESUMIDO")
    resumos = [
        SimpleNamespace(
            tipo_op="SAIDA",
            valor_contabil=Decimal("12000.00"),
            cfop="5102",
            cst_csosn="01",
            valor_pis=Decimal("0.00"),
            valor_cofins=Decimal("0.00"),
        ),
        SimpleNamespace(
            tipo_op="ENTRADA",
            valor_contabil=Decimal("2000.00"),
            cfop="1556",
            cst_csosn="50",
            valor_pis=Decimal("33.00"),
            valor_cofins=Decimal("152.00"),
        ),
    ]
    saldos = [
        SimpleNamespace(
            grupo_canonico="RECEITA_BRUTA",
            nome_conta="Receita",
            debitos=Decimal("0.00"),
            creditos=Decimal("10000.00"),
            saldo_atual=Decimal("10000.00"),
        ),
        SimpleNamespace(
            grupo_canonico="CAIXA_EQUIVALENTES",
            nome_conta="Caixa",
            debitos=Decimal("0.00"),
            creditos=Decimal("500.00"),
            saldo_atual=Decimal("-500.00"),
        ),
        SimpleNamespace(
            grupo_canonico="OUTROS",
            nome_conta="Conta Transitória",
            debitos=Decimal("100.00"),
            creditos=Decimal("0.00"),
            saldo_atual=Decimal("100.00"),
        ),
    ]
    db = _fake_db(vinculo, resumos, saldos)

    res = montar_previa_sped(db, uuid4(), uuid4(), "2026-11")

    assert res["status"] == "PENDENCIA"
    codigos = {d["codigo"] for d in res["divergencias"]}
    assert codigos == {
        "SPED_RECEITA_DIVERGENTE",
        "EFD_CONTRIB_CREDITO_VEDADO",
        "ECD_CAIXA_CREDOR",
        "ECD_TRANSITORIA_NAO_ZERADA",
    }


def test_sped_previa_sem_dados():
    db = _fake_db(None, [], [])
    res = montar_previa_sped(db, uuid4(), uuid4(), "2026-11")
    assert res["status"] == "SEM_DADOS"
    assert res["possui_dados"] is False


def test_sped_previa_sem_base_receita_nao_marca_pronto():
    vinculo = SimpleNamespace(codi_emp=99, regime_dominio="LUCRO REAL")
    resumos = [
        SimpleNamespace(
            tipo_op="ENTRADA",
            valor_contabil=Decimal("3383.07"),
            cfop="1933",
            cst_csosn="00",
            valor_pis=Decimal("0.00"),
            valor_cofins=Decimal("0.00"),
        )
    ]
    db = _fake_db(vinculo, resumos, [])

    res = montar_previa_sped(db, uuid4(), uuid4(), "2026-11")

    assert res["status"] == "PENDENCIA"
    codigos = {d["codigo"] for d in res["divergencias"]}
    assert "SPED_SEM_BASE_CONCILIACAO" in codigos


def test_sped_previa_receita_parcial_alerta_pendencia():
    vinculo = SimpleNamespace(codi_emp=99, regime_dominio="LUCRO REAL")
    resumos = [
        SimpleNamespace(
            tipo_op="SAIDA",
            valor_contabil=Decimal("50000.00"),
            cfop="5933",
            cst_csosn="01",
            valor_pis=Decimal("0.00"),
            valor_cofins=Decimal("0.00"),
        )
    ]
    db = _fake_db(vinculo, resumos, [])

    res = montar_previa_sped(db, uuid4(), uuid4(), "2026-11")

    assert res["status"] == "PENDENCIA"
    codigos = {d["codigo"] for d in res["divergencias"]}
    assert "SPED_RECEITA_PARCIAL" in codigos


def test_sped_previa_considera_servico_retencao_na_receita_fiscal():
    vinculo = SimpleNamespace(codi_emp=99, regime_dominio="LUCRO REAL")
    resumos = [
        SimpleNamespace(
            tipo_op="SERVICO_RETENCAO",
            valor_contabil=Decimal("120000.00"),
            cfop="901",
            cst_csosn=None,
            valor_pis=Decimal("0.00"),
            valor_cofins=Decimal("0.00"),
        )
    ]
    saldos = [
        SimpleNamespace(
            grupo_canonico="RECEITA_BRUTA",
            nome_conta="Receita de Serviços Hospitalares",
            debitos=Decimal("0.00"),
            creditos=Decimal("120000.00"),
            saldo_atual=Decimal("120000.00"),
        )
    ]
    db = _fake_db(vinculo, resumos, saldos)

    res = montar_previa_sped(db, uuid4(), uuid4(), "2026-11")

    assert res["status"] == "PRONTO"
    assert res["memoria"]["receita_fiscal"] == 120000.0
    assert res["memoria"]["receita_contabil"] == 120000.0
