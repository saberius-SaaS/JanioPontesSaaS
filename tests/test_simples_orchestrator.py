"""Testes unitários síncronos do orquestrador e rotas do Simples Nacional (Fase B / S3)."""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from app.models.simples_apuracao import ApuracaoSimplesNacional
from app.schemas.simples_apuracao import SimplesCalculoInput, SimplesReceitaAnexoItem
from app.services.dominio.simples.simples_orchestrator import (
    liberar_lote_para_dominio,
    obter_modo_simples,
    processar_calculo_simples,
)


def test_obter_modo_simples_default_dry_run(monkeypatch):
    monkeypatch.delenv("SIMPLES_AUTONOMO_MODO", raising=False)
    assert obter_modo_simples() == "DRY_RUN"

    monkeypatch.setenv("SIMPLES_AUTONOMO_MODO", "invalido")
    assert obter_modo_simples() == "DRY_RUN"

    monkeypatch.setenv("SIMPLES_AUTONOMO_MODO", "shadow")
    assert obter_modo_simples() == "SHADOW"


def test_processar_calculo_simples_persiste_previa_dry_run(monkeypatch):
    monkeypatch.delenv("SIMPLES_AUTONOMO_MODO", raising=False)
    tenant_id = uuid4()
    cliente_id = uuid4()

    db = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = None

    payload = SimplesCalculoInput(
        cliente_id=cliente_id,
        competencia="2026-11",
        codi_emp="101",
        rbt12=Decimal("180000.00"),
        folha_12m=Decimal("0.00"),
        itens_receita=[SimplesReceitaAnexoItem(anexo="I", receita_mes=Decimal("15000.00"))],
        das_dominio=Decimal("600.00"),
    )

    ap = processar_calculo_simples(db=db, tenant_id=tenant_id, payload=payload)

    assert isinstance(ap, ApuracaoSimplesNacional)
    assert ap.modo_execucao == "DRY_RUN"
    assert ap.status == "PRONTO"
    assert ap.das_calculado == Decimal("600.00")
    assert ap.diferenca_valor == Decimal("0.00")
    db.add.assert_called_once()
    db.commit.assert_called_once()


def test_liberar_lote_para_dominio_libera_apenas_pronto():
    tenant_id = uuid4()
    usuario_id = uuid4()
    id_pronto = uuid4()
    id_bloqueado = uuid4()
    id_inexistente = uuid4()

    ap_pronto = SimpleNamespace(
        id=id_pronto,
        status="PRONTO",
        liberado_para_dominio=False,
        aprovado_em=None,
        aprovado_por_id=None,
    )
    ap_bloqueado = SimpleNamespace(
        id=id_bloqueado,
        status="BLOQUEADO",
        liberado_para_dominio=False,
        aprovado_em=None,
        aprovado_por_id=None,
    )

    db = MagicMock()
    db.execute.return_value.scalars.return_value.all.return_value = [ap_pronto, ap_bloqueado]

    resp = liberar_lote_para_dominio(
        db=db,
        tenant_id=tenant_id,
        apuracao_ids=[id_pronto, id_bloqueado, id_inexistente],
        usuario_id=usuario_id,
    )

    assert resp.liberados == 1
    assert resp.ignorados == 2
    assert ap_pronto.status == "LIBERADO_DOMINIO"
    assert ap_pronto.liberado_para_dominio is True
    assert ap_pronto.aprovado_por_id == usuario_id
    assert ap_bloqueado.status == "BLOQUEADO"
    db.commit.assert_called_once()
