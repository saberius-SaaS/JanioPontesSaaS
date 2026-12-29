"""
Testes unitários síncronos para o serviço de Prévia Validada da DAPI (ICMS-MG).
100% isolados (zero requisições HTTP e zero I/O externo).
"""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from app.models.dapi_apuracao import ApuracaoDapi
from app.models.tarefa import Tarefa
from app.services.dominio.dapi_previa_service import (
    aprovar_lote_dapi,
    montar_previa_dapi,
)


def _mock_exec_sequence(*results):
    """Cria um mock de db.execute que devolve cada item da sequência."""
    itens = []
    for res in results:
        r = MagicMock()
        if isinstance(res, list):
            r.scalars.return_value.all.return_value = res
            r.scalar_one_or_none.return_value = res[0] if res else None
        else:
            r.scalar_one_or_none.return_value = res
            r.scalars.return_value.all.return_value = [res] if res is not None else []
        itens.append(r)
    return itens


def test_montar_previa_dapi_sem_vinculo_retorna_sem_dados():
    db = MagicMock()
    db.execute.side_effect = _mock_exec_sequence(None, None)

    res = montar_previa_dapi(db, uuid4(), uuid4(), "2026-11")

    assert res["status"] == "SEM_DADOS"
    assert res["possui_dados"] is False
    assert res["liberado_para_dominio"] is False
    assert res["divergencias"] == []


def test_montar_previa_dapi_pronto_sem_divergencias():
    db = MagicMock()
    vinculo = SimpleNamespace(codi_emp="101")
    resumos = [
        SimpleNamespace(tipo_op="SAIDA", valor_icms=Decimal("1000.00"), valor_ipi=Decimal("0"), cfop="5102", cst_csosn="000"),
        SimpleNamespace(tipo_op="ENTRADA", valor_icms=Decimal("400.00"), valor_ipi=Decimal("0"), cfop="1102", cst_csosn="000"),
    ]
    apuracoes = [
        SimpleNamespace(tributo="ICMS", valor_apurado=Decimal("600.00")),
    ]
    db.execute.side_effect = _mock_exec_sequence(vinculo, resumos, [], apuracoes, None)

    res = montar_previa_dapi(db, uuid4(), uuid4(), "2026-11")

    assert res["status"] == "PRONTO"
    assert res["possui_dados"] is True
    assert res["memoria"]["debitos_icms"] == 1000.0
    assert res["memoria"]["creditos_icms"] == 400.0
    assert res["memoria"]["icms_liquido_estimado"] == 600.0
    assert res["memoria"]["diferenca_batimento"] == 0.0
    assert res["divergencias"] == []
    assert res["liberado_para_dominio"] is False


def test_montar_previa_dapi_detecta_divergencias():
    db = MagicMock()
    vinculo = SimpleNamespace(codi_emp="202")
    resumos = [
        SimpleNamespace(tipo_op="SAIDA", valor_icms=Decimal("1000.00"), valor_ipi=Decimal("0"), cfop="5102", cst_csosn="000"),
        SimpleNamespace(tipo_op="ENTRADA", valor_icms=Decimal("100.00"), valor_ipi=Decimal("0"), cfop="1556", cst_csosn="000"),
    ]
    docs = [
        SimpleNamespace(cancelada="S", valor_contabil=Decimal("250.00")),
    ]
    apuracoes = [
        SimpleNamespace(tributo="ICMS", valor_apurado=Decimal("500.00")),
    ]
    db.execute.side_effect = _mock_exec_sequence(vinculo, resumos, docs, apuracoes, None)

    res = montar_previa_dapi(db, uuid4(), uuid4(), "2026-11")

    codigos = {d["codigo"] for d in res["divergencias"]}
    assert res["status"] == "PENDENCIA"
    assert "DAPI_CREDITO_VEDADO" in codigos
    assert "DAPI_NOTA_CANCELADA_VALOR" in codigos
    assert "DAPI_BATIMENTO_ICMS" in codigos


def test_aprovar_lote_dapi_persiste_aprovacao_e_cria_tarefa():
    tenant_id = uuid4()
    user_id = uuid4()
    cli_pronto = uuid4()
    cli_pendencia = uuid4()
    cli_sem_dados = uuid4()

    db = MagicMock()
    adicionados = []
    db.add.side_effect = adicionados.append

    vinculo_ok = SimpleNamespace(codi_emp="10")
    resumos_ok = [
        SimpleNamespace(tipo_op="SAIDA", valor_icms=Decimal("500.00"), valor_ipi=Decimal("0"), cfop="5102", cst_csosn="000"),
    ]
    apur_ok = [SimpleNamespace(tributo="ICMS", valor_apurado=Decimal("500.00"))]

    vinculo_div = SimpleNamespace(codi_emp="20")
    resumos_div = [
        SimpleNamespace(tipo_op="ENTRADA", valor_icms=Decimal("50.00"), valor_ipi=Decimal("0"), cfop="1556", cst_csosn="000"),
    ]

    db.execute.side_effect = _mock_exec_sequence(
        # cli_pronto: montar_previa_dapi + busca existente
        vinculo_ok, resumos_ok, [], apur_ok, None, None,
        # cli_pendencia: montar_previa_dapi
        vinculo_div, resumos_div, [], [], None,
        # cli_sem_dados: montar_previa_dapi
        None, None,
    )

    res = aprovar_lote_dapi(
        db=db,
        tenant_id=tenant_id,
        cliente_ids=[cli_pronto, cli_pendencia, cli_sem_dados],
        competencia="2026-11",
        usuario_id=user_id,
    )

    assert res["aprovados_count"] == 1
    assert res["tarefas_auditar_count"] == 1
    assert res["ignorados_count"] == 1
    assert db.commit.called

    aprovacao_salva = next(o for o in adicionados if isinstance(o, ApuracaoDapi))
    assert aprovacao_salva.cliente_id == cli_pronto
    assert aprovacao_salva.liberado_para_dominio is True
    assert aprovacao_salva.status == "LIBERADO_DOMINIO"

    tarefa_criada = next(o for o in adicionados if isinstance(o, Tarefa))
    assert tarefa_criada.cliente_id == cli_pendencia
    assert tarefa_criada.departamento == "FISCAL"
    assert "DAPI_CREDITO_VEDADO" in tarefa_criada.notas_validacao
