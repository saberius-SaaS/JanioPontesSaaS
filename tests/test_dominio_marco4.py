"""
Testes unitários e de integração do Marco 4 (CDC, Reconciliação, Lote, Piloto e Scheduler).
100% síncronos, zero chamadas HTTP/Sybase reais, < 0.50s por teste.
"""
import asyncio
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock
import uuid

from fastapi import HTTPException
import pytest

from agent_dominio.local_spooler import LocalSpooler
from agent_dominio.safety_guard import now_brt
from agent_dominio.sync_runner import DominioSyncRunner
from app.models.cliente import Cliente
from app.models.dominio import (
    DominioAgente,
    DominioComando,
    DominioEmpresaVinculo,
    DominioFiscalResumoTributario,
)
from app.models.tarefa import Tarefa
from app.models.tenant import Tenant
from app.models.usuario import Usuario
from app.routers.dominio.hub_routes import excluir_agente
from app.routers.dominio.scheduler_routes import (
    scheduler_dominio_health_check,
    scheduler_dominio_sync_noturno,
)
from app.services.dominio import (
    aprovar_calibracao_em_lote,
    processar_cdc_deltas,
    processar_fatos_geradores,
    processar_reconciliacao_hash,
)


def test_cdc_bootstrap_watermark_e_settle_window_agente(tmp_path):
    spooler = LocalSpooler(str(tmp_path / "spool.db"))
    reader = MagicMock()
    client = MagicMock()
    guard = MagicMock()
    guard.is_circuit_open.return_value = False
    guard.is_heavy_window_open.return_value = True

    runner = DominioSyncRunner(
        reader=reader,
        spooler=spooler,
        client=client,
        safety_guard=guard,
        bootstrap_cdc_on_zero=True,
    )

    # 1) Bootstrap quando ultimo_seq == 0
    reader.execute_query.return_value = ([{"max_seq": 5000}], 5)
    runner._poll_cdc_deltas(0, settle_minutes=10)
    reader.execute_query.assert_called_with("Q01B_CDC_AUDADOS_MAX_SEQ")
    assert spooler.get_watermark("ultimo_seq_audados") == "5000"
    assert spooler.count_pending() == 0

    # 2) Settle Window: linha 5001 antiga (> 10 min), linha 5002 recente (< 10 min)
    agora = now_brt().replace(tzinfo=None)
    antiga = (agora - timedelta(minutes=25)).strftime("%Y-%m-%d %H:%M:%S")
    recente = (agora - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")
    reader.execute_query.return_value = (
        [
            {"sequencial": 5001, "table_id": 2056, "codi_emp": 10, "data_hora": antiga},
            {"sequencial": 5002, "table_id": 2056, "codi_emp": 11, "data_hora": recente},
        ],
        8,
    )
    runner._poll_cdc_deltas(5000, settle_minutes=10)
    assert spooler.get_watermark("ultimo_seq_audados") == "5001"
    assert spooler.count_pending() == 1


def test_cdc_deltas_backend_settle_window_e_deduplicacao(db):
    tenant = Tenant(razao_social="CDC Tenant", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    agente = DominioAgente(tenant_id=tenant.id, nome="JP01-CDC", status="ONLINE")
    db.add(agente)
    db.flush()

    agora = datetime(2026, 12, 16, 10, 30, 0)
    antiga = "2026-12-16 10:00:00"
    recente = "2026-12-16 10:25:00"

    from app.core.timezone import para_brasilia

    res1 = processar_cdc_deltas(
        db,
        tenant_id=tenant.id,
        agente_id=agente.id,
        records=[
            {"sequencial": 1, "table_id": 1000, "codi_emp": 10, "data_hora": antiga},
            {"sequencial": 2, "table_id": 2056, "codi_emp": 10, "data_hora": antiga},
            {"sequencial": 3, "table_id": 2056, "codi_emp": 11, "data_hora": recente},
        ],
        settle_minutes=10,
        now_br=para_brasilia(agora),
    )
    assert res1["comandos_criados"] == 2
    assert res1["ignorados_settle"] == 1
    assert res1["competencias"] == ["12/2026"]

    # Segunda chamada idêntica não duplica comandos PENDENTE
    res2 = processar_cdc_deltas(
        db,
        tenant_id=tenant.id,
        agente_id=agente.id,
        records=[{"sequencial": 4, "table_id": 2056, "codi_emp": 12, "data_hora": antiga}],
        settle_minutes=10,
        now_br=para_brasilia(agora),
    )
    assert res2["comandos_criados"] == 0


def test_reconciliacao_hash_agenda_resync_em_divergencia(db):
    tenant = Tenant(razao_social="Hash Tenant", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    agente = DominioAgente(tenant_id=tenant.id, nome="JP01-HASH", status="ONLINE")
    cli = Cliente(tenant_id=tenant.id, cliente="Emp Hash", cnpj="33333333000133", status="ATIVO")
    db.add_all([agente, cli])
    db.flush()

    vinculo = DominioEmpresaVinculo(
        tenant_id=tenant.id, cliente_id=cli.id, codi_emp=44, cnpj="33333333000133"
    )
    resumo = DominioFiscalResumoTributario(
        tenant_id=tenant.id,
        cliente_id=cli.id,
        codi_emp=44,
        competencia="11/2026",
        tipo_op="SAIDA",
        cfop="5102",
        valor_contabil=Decimal("1000.00"),
    )
    db.add_all([vinculo, resumo])
    db.flush()

    res = processar_reconciliacao_hash(
        db,
        tenant_id=tenant.id,
        agente_id=agente.id,
        competencia="11/2026",
        records=[{"codi_emp": 44, "qtd_saidas": 10, "soma_saidas": 1500.00, "max_pk": 99}],
    )
    assert res["divergentes"] == [44]
    assert res["re_sync_agendado"] is True


def test_aprovar_calibracao_em_lote_respeita_trava_manual(db):
    tenant = Tenant(razao_social="Lote Tenant", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    c1 = Cliente(tenant_id=tenant.id, cliente="Destravado", cnpj="44444444000144", status="ATIVO", regime="SIMPLES")
    c2 = Cliente(tenant_id=tenant.id, cliente="Travado", cnpj="55555555000155", status="ATIVO", regime="SIMPLES")
    db.add_all([c1, c2])
    db.flush()

    v1 = DominioEmpresaVinculo(
        tenant_id=tenant.id,
        cliente_id=c1.id,
        codi_emp=1,
        cnpj="44444444000144",
        situacao_dominio="I",
        regime_dominio="LUCRO PRESUMIDO",
        bloquear_sobrescrita_manual=False,
    )
    v2 = DominioEmpresaVinculo(
        tenant_id=tenant.id,
        cliente_id=c2.id,
        codi_emp=2,
        cnpj="55555555000155",
        situacao_dominio="I",
        regime_dominio="LUCRO REAL",
        bloquear_sobrescrita_manual=True,
    )
    db.add_all([v1, v2])
    db.commit()

    res = aprovar_calibracao_em_lote(db, tenant_id=tenant.id)
    assert res["aprovados"] == 1
    assert res["ignorados_trava"] == 1
    db.refresh(c1)
    db.refresh(c2)
    assert c1.status == "INATIVO"
    assert c1.regime == "LUCRO PRESUMIDO"
    assert c2.status == "ATIVO"


def test_piloto_obrigacoes_cria_apenas_para_empresa_piloto(db, monkeypatch):
    monkeypatch.setenv("DOMINIO_AUTONOMOUS_MUTATIONS", "false")
    tenant = Tenant(razao_social="Piloto Tenant", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    c_piloto = Cliente(tenant_id=tenant.id, cliente="Emp Piloto", cnpj="66666666000166", status="ATIVO")
    c_normal = Cliente(tenant_id=tenant.id, cliente="Emp Normal", cnpj="77777777000177", status="ATIVO")
    db.add_all([c_piloto, c_normal])
    db.flush()

    vp = DominioEmpresaVinculo(
        tenant_id=tenant.id,
        cliente_id=c_piloto.id,
        codi_emp=70,
        cnpj="66666666000166",
        piloto_obrigacoes_ativo=True,
    )
    vn = DominioEmpresaVinculo(
        tenant_id=tenant.id,
        cliente_id=c_normal.id,
        codi_emp=71,
        cnpj="77777777000177",
        piloto_obrigacoes_ativo=False,
    )
    db.add_all([vp, vn])
    db.commit()

    res = processar_fatos_geradores(
        db,
        tenant_id=tenant.id,
        mes_ano="11/2026",
        eventos=[
            {"codi_emp": 70, "fato_codigo": "RETENCAO_SERVICO"},
            {"codi_emp": 71, "fato_codigo": "RETENCAO_SERVICO"},
        ],
    )
    assert res["criadas"] == 1
    assert res["simuladas"] == 1
    tarefas = db.query(Tarefa).filter(Tarefa.tenant_id == tenant.id).all()
    assert len(tarefas) == 1
    assert tarefas[0].cliente_id == c_piloto.id


def test_scheduler_dominio_health_e_sync_noturno(db):
    tenant = Tenant(razao_social="Sched Tenant", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    ag = DominioAgente(tenant_id=tenant.id, nome="DMCONTABIL", status="ONLINE")
    db.add(ag)
    db.commit()

    res_health = asyncio.run(scheduler_dominio_health_check(db=db, _auth=True))
    assert "status_geral" in res_health

    res_sync = asyncio.run(scheduler_dominio_sync_noturno(db=db, _auth=True))
    assert res_sync["agentes_avaliados"] >= 1
    assert res_sync["comandos_enfileirados"] >= 3
    cmds = db.query(DominioComando).filter(DominioComando.agente_id == ag.id).all()
    nomes = {c.comando for c in cmds}
    assert {"SYNC_CADASTRO", "SYNC_COMPETENCIA", "RECONCILIAR_PARTICAO"}.issubset(nomes)


def test_excluir_agente_bloqueia_online_e_remove_offline(db):
    tenant = Tenant(razao_social="Del Agente Tenant", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    admin = Usuario(
        tenant_id=tenant.id,
        nome="Admin",
        email=f"admin_{uuid.uuid4().hex[:6]}@teste.com",
        nivel="ADMIN",
        ativo=True,
    )
    ag_on = DominioAgente(tenant_id=tenant.id, nome="ONLINE_AG", status="ONLINE")
    ag_off = DominioAgente(tenant_id=tenant.id, nome="OFFLINE_AG", status="OFFLINE")
    db.add_all([admin, ag_on, ag_off])
    db.commit()

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(excluir_agente(agente_id=ag_on.id, db=db, current_user=admin))
    assert exc_info.value.status_code == 400

    res = asyncio.run(excluir_agente(agente_id=ag_off.id, db=db, current_user=admin))
    assert res == {"deleted": True}
    assert db.query(DominioAgente).filter(DominioAgente.id == ag_off.id).first() is None
