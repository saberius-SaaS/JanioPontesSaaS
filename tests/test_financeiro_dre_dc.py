"""Testes unitários do lançamento manual Débito/Crédito na DRE Gerencial."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.routers.financeiro_relatorios import (
    DreLancamentoDCRequest,
    criar_dre_lancamento_dc,
)


def _mock_user():
    return SimpleNamespace(tenant_id=uuid4(), email="admin@teste.com", nome="Admin")


def test_dre_lancamento_dc_rejeita_contas_iguais():
    user = _mock_user()
    conta_id = uuid4()
    payload = DreLancamentoDCRequest(
        conta_bancaria_id=uuid4(),
        conta_debito_id=conta_id,
        conta_credito_id=conta_id,
        valor=Decimal("100.00"),
        data=date(2026, 12, 23),
        descricao="Transferência inválida",
    )
    with pytest.raises(HTTPException) as exc:
        criar_dre_lancamento_dc(payload=payload, db=MagicMock(), current_user=user)
    assert exc.value.status_code == 400


def test_dre_lancamento_dc_cria_par_debito_e_credito():
    user = _mock_user()
    banco = SimpleNamespace(id=uuid4(), tenant_id=user.tenant_id)
    debito = SimpleNamespace(id=uuid4(), tenant_id=user.tenant_id)
    credito = SimpleNamespace(id=uuid4(), tenant_id=user.tenant_id)

    db = MagicMock()
    db.query.return_value.filter.return_value.first.side_effect = [banco, debito, credito]
    adicionados = []
    db.add.side_effect = lambda obj: adicionados.append(obj)

    payload = DreLancamentoDCRequest(
        conta_bancaria_id=banco.id,
        conta_debito_id=debito.id,
        conta_credito_id=credito.id,
        valor=Decimal("250.50"),
        data=date(2026, 12, 23),
        descricao="Ajuste de classificação",
    )

    resp = criar_dre_lancamento_dc(payload=payload, db=db, current_user=user)

    assert resp["ok"] is True
    assert resp["valor"] == 250.50
    assert len(adicionados) == 2

    mov_d, mov_c = adicionados
    assert mov_d.tipo == "saida"
    assert mov_d.plano_conta_id == debito.id
    assert mov_d.afeta_resultado is True
    assert mov_c.tipo == "entrada"
    assert mov_c.plano_conta_id == credito.id
    assert mov_c.afeta_resultado is True
    assert mov_d.transferencia_grupo_id == mov_c.transferencia_grupo_id
    db.commit.assert_called_once()


def test_dre_lancamento_dc_sem_conta_bancaria():
    user = _mock_user()
    debito = SimpleNamespace(id=uuid4(), tenant_id=user.tenant_id)
    credito = SimpleNamespace(id=uuid4(), tenant_id=user.tenant_id)

    db = MagicMock()
    db.query.return_value.filter.return_value.first.side_effect = [debito, credito]
    adicionados = []
    db.add.side_effect = lambda obj: adicionados.append(obj)

    payload = DreLancamentoDCRequest(
        conta_bancaria_id=None,
        conta_debito_id=debito.id,
        conta_credito_id=credito.id,
        valor=Decimal("150.00"),
        data=date(2026, 12, 23),
        descricao="Reclassificação gerencial sem banco",
    )

    resp = criar_dre_lancamento_dc(payload=payload, db=db, current_user=user)

    assert resp["ok"] is True
    assert resp["valor"] == 150.00
    assert len(adicionados) == 2

    mov_d, mov_c = adicionados
    assert mov_d.conta_bancaria_id is None
    assert mov_c.conta_bancaria_id is None
    assert mov_d.plano_conta_id == debito.id
    assert mov_c.plano_conta_id == credito.id
    db.commit.assert_called_once()
