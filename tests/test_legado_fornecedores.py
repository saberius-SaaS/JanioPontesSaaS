"""Testes síncronos para importação conjunta de fornecedores e contas a pagar do legado."""
from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.models.financeiro import FinanceiroTitulo
from app.models.financeiro_gerencial import FinanceiroFornecedor
from app.services.financeiro.legado_importer import importar_titulos_legado


def _make_db_mock(plano_id: uuid.UUID, conta_id: uuid.UUID) -> MagicMock:
    db = MagicMock()
    plano = SimpleNamespace(id=plano_id, codigo="3.1.01", tradutor="189", aceita_lancamento=True)
    conta = SimpleNamespace(id=conta_id, nome="Itaú", conta="30913-0")

    def query_side_effect(model):
        q = MagicMock()
        name = getattr(model, "__name__", "")
        if name == "FinanceiroPlanoConta":
            q.filter.return_value.all.return_value = [plano]
        elif name == "FinanceiroContaBancaria":
            q.filter.return_value.all.return_value = [conta]
        elif name == "FinanceiroFornecedor":
            q.filter.return_value.all.return_value = []
        elif name == "FinanceiroTitulo":
            q.filter.return_value.all.return_value = []
        return q

    db.query.side_effect = query_side_effect
    return db


def test_importar_contas_pagar_com_fornecedores_dry_run_e_gravacao():
    tenant_id = uuid.uuid4()
    plano_id = uuid.uuid4()
    conta_id = uuid.uuid4()

    forn_csv = (
        '"codigo_estabelecimento","codigo_fornecedor","nome_fornecedor","nome_fantasia","cnpj","telefone","email","tradutor"\n'
        '"1","16","ALGAR TELECOM","ALGAR","99","3321.0000",NULL,"189"\n'
        '"1","18","CEMIG","CEMIG","06981180000116",NULL,"cemig@cemig.com.br","274"\n'
    ).encode("utf-8")

    tit_csv = (
        '"codigo_estabelecimento","id","codigo_fornecedor","numero_documento","historico","data_vencimento","data_pagamento","valor","situacao","banco_cobranca"\n'
        '"1","12203","16","2026-Cel-12/12","Fatura Algar","2026-12-21",NULL,"57.24","A","30913-0"\n'
        '"1","11812","18","2025-15/30","Parcela Zerada","2026-12-31",NULL,"0.00","A","30913-0"\n'
    ).encode("utf-8")

    db_dry = _make_db_mock(plano_id, conta_id)
    res_dry = importar_titulos_legado(
        db=db_dry,
        tenant_id=tenant_id,
        conteudo_bytes=tit_csv,
        filename="contas_pagar.csv",
        dry_run=True,
        fornecedores_bytes=forn_csv,
        fornecedores_filename="fornecedores.csv",
    )
    assert res_dry["dry_run"] is True
    assert res_dry["novos"] == 1
    assert res_dry["fornecedores_novos"] == 2
    assert db_dry.commit.call_count == 0

    db_real = _make_db_mock(plano_id, conta_id)
    res_real = importar_titulos_legado(
        db=db_real,
        tenant_id=tenant_id,
        conteudo_bytes=tit_csv,
        filename="contas_pagar.csv",
        dry_run=False,
        fornecedores_bytes=forn_csv,
        fornecedores_filename="fornecedores.csv",
    )
    assert res_real["novos"] == 1
    assert res_real["fornecedores_novos"] == 2
    assert db_real.commit.call_count == 1

    added_objs = [call.args[0] for call in db_real.add.call_args_list]
    forns = [o for o in added_objs if isinstance(o, FinanceiroFornecedor)]
    tits = [o for o in added_objs if isinstance(o, FinanceiroTitulo)]
    assert len(forns) == 2
    assert forns[0].cnpj_cpf is None  # "99" ignorado
    assert forns[1].cnpj_cpf == "06981180000116"
    assert len(tits) == 1
    assert tits[0].fornecedor_id == forns[0].id
    assert tits[0].fornecedor_nome == "ALGAR TELECOM"
    assert tits[0].plano_conta_id == plano_id
    assert tits[0].conta_bancaria_id == conta_id
    assert tits[0].natureza == "pagar"
