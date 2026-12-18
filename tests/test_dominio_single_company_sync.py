"""
Testes unitários para liberação segura de SYNC_COMPETENCIA unitário (1 empresa)
em horário comercial, filtro SQL Q03B, validação no Hub e resiliência do spooler.
"""
import os
import uuid
from datetime import datetime
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi import HTTPException

from agent_dominio.cloud_client import DominioCloudClient
from agent_dominio.local_spooler import LocalSpooler
from agent_dominio.safety_guard import SybaseSafetyGuard, _BRT
from agent_dominio.sybase_reader import SybaseReader
from agent_dominio.sync_runner import DominioSyncRunner
from app.routers.dominio.hub_routes import _validar_janela_comando_dominio


def test_sybase_reader_allow_business_hours_mas_respeita_circuit_breaker(monkeypatch):
    mock_cursor = MagicMock()
    mock_cursor.description = [("codi_emp",)]
    mock_cursor.fetchall.return_value = [(294,)]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value = mock_cursor

    guard = SybaseSafetyGuard(allow_heavy_anytime=False)
    monkeypatch.setattr(guard, "is_heavy_window_open", lambda now=None: False)

    reader = SybaseReader(connection_factory=lambda: mock_conn, safety_guard=guard)

    # Sem allow_business_hours: bloqueado no expediente
    with pytest.raises(RuntimeError, match="horário comercial"):
        reader.execute_query("Q04_FISCAL_RESUMO_TRIBUTARIO", (294, "2026-12-01", "2026-12-31"))

    # Com allow_business_hours=True: permitido com timeout reduzido
    rows, _ = reader.execute_query(
        "Q04_FISCAL_RESUMO_TRIBUTARIO",
        (294, "2026-12-01", "2026-12-31"),
        allow_business_hours=True,
        timeout_override=8,
    )
    assert rows == [{"codi_emp": 294}]
    assert mock_conn.timeout == 8

    # Mesmo com allow_business_hours=True, circuit breaker aberto SEMPRE bloqueia
    guard.record_health("ERRO", None)
    with pytest.raises(RuntimeError, match="Circuit breaker"):
        reader.execute_query(
            "Q04_FISCAL_RESUMO_TRIBUTARIO",
            (294, "2026-12-01", "2026-12-31"),
            allow_business_hours=True,
        )


def test_sync_runner_horario_comercial_exige_codi_emp_unico_e_usa_q03b(tmp_path, monkeypatch):
    spooler = LocalSpooler(os.path.join(str(tmp_path), "spool.db"))
    guard = SybaseSafetyGuard(max_latency_ms=800, sleep_fn=lambda _: None)
    monkeypatch.setattr(guard, "is_heavy_window_open", lambda now=None: False)

    executed_queries = []

    def fake_execute(query_id, params=(), *, allow_business_hours=False, timeout_override=None):
        executed_queries.append((query_id, params, allow_business_hours, timeout_override))
        if query_id == "Q03B_SINAIS_COMPETENCIA_EMPRESA":
            return ([{"codi_emp": 294, "qtd_entradas": 10, "qtd_saidas": 0, "qtd_servicos": 5, "qtd_folha": 2}], 20)
        return ([], 10)

    reader = SybaseReader(connection_factory=lambda: MagicMock(), safety_guard=guard)
    monkeypatch.setattr(reader, "execute_query", fake_execute)

    mock_http = MagicMock()
    resp_ack = MagicMock()
    resp_ack.json.return_value = {"ok": True}
    mock_http.post.return_value = resp_ack

    client = DominioCloudClient(
        base_url="https://app.example.com",
        agent_id=str(uuid.uuid4()),
        hmac_secret="segredo",
        http_client=mock_http,
    )
    runner = DominioSyncRunner(reader=reader, spooler=spooler, client=client, safety_guard=guard)

    # 1) Sem codi_emp no horário comercial -> adiado
    runner._handle_command({"id": "cmd-lote", "comando": "SYNC_COMPETENCIA", "parametros": {"competencia": "12/2026"}})
    ack_lote = mock_http.post.call_args_list[0].kwargs["content"]
    assert b"deferred" in ack_lote and executed_queries == []

    # 2) Com codi_emp único -> executa Q03B filtrada e queries da empresa com timeout=8
    runner._handle_command(
        {"id": "cmd-unit", "comando": "SYNC_COMPETENCIA", "parametros": {"competencia": "12/2026", "codi_emp": 294}}
    )
    assert executed_queries[0][0] == "Q03B_SINAIS_COMPETENCIA_EMPRESA"
    assert executed_queries[0][1][0] == 294
    assert executed_queries[0][2] is True
    assert executed_queries[0][3] == 8
    assert all(q[0] != "Q03_SINAIS_COMPETENCIA" for q in executed_queries)


def test_spooler_prioriza_novos_lotes_e_marca_erro_permanente_em_400(tmp_path):
    spooler = LocalSpooler(os.path.join(str(tmp_path), "spool.db"))
    b_antigo = spooler.enqueue_batch(query_id="Q09_FISCAL_DOCS_AUDITORIA", records=[{"codi_emp": 1}], competencia="09/2021")
    for _ in range(3):
        spooler.mark_failed_attempt(b_antigo, "400 Bad Request")
    b_novo = spooler.enqueue_batch(query_id="Q04_FISCAL_RESUMO_TRIBUTARIO", records=[{"codi_emp": 294}], competencia="12/2026")

    # Lote novo (0 tentativas) vem antes do antigo com falhas
    pendentes = spooler.list_pending_batches(limit=10)
    assert [p["batch_uuid"] for p in pendentes] == [b_novo, b_antigo]

    mock_http = MagicMock()
    req = httpx.Request("POST", "https://app.example.com/api/v1/dominio/ingest")
    resp_400 = httpx.Response(400, request=req)
    err_400 = httpx.HTTPStatusError("400 Bad Request", request=req, response=resp_400)
    resp_ok = MagicMock()
    resp_ok.json.return_value = {"status": "PROCESSADO"}

    mock_http.post.side_effect = [resp_ok, err_400]
    client = DominioCloudClient(
        base_url="https://app.example.com",
        agent_id=str(uuid.uuid4()),
        hmac_secret="segredo",
        http_client=mock_http,
    )
    runner = DominioSyncRunner(
        reader=SybaseReader(connection_factory=lambda: MagicMock()),
        spooler=spooler,
        client=client,
    )
    enviados = runner.flush_spooler(limit=10)
    assert enviados == 1
    assert spooler.count_pending() == 0


def test_hub_valida_janela_comercial_codi_emp_obrigatorio():
    seg_manha = datetime(2026, 12, 14, 10, 0, tzinfo=_BRT)
    seg_noite = datetime(2026, 12, 14, 19, 0, tzinfo=_BRT)
    sabado = datetime(2026, 12, 19, 10, 0, tzinfo=_BRT)

    # Horário comercial sem codi_emp -> bloqueado (HTTP 400)
    with pytest.raises(HTTPException) as exc_info:
        _validar_janela_comando_dominio("SYNC_COMPETENCIA", {"competencia": "12/2026"}, agora=seg_manha)
    assert exc_info.value.status_code == 400

    # Horário comercial com codi_emps (lote) -> bloqueado (HTTP 400)
    with pytest.raises(HTTPException):
        _validar_janela_comando_dominio("SYNC_COMPETENCIA", {"competencia": "12/2026", "codi_emps": [1, 2]}, agora=seg_manha)

    # Horário comercial com 1 codi_emp -> permitido
    _validar_janela_comando_dominio("SYNC_COMPETENCIA", {"competencia": "12/2026", "codi_emp": 294}, agora=seg_manha)

    # Fora do horário comercial ou fim de semana sem codi_emp -> permitido
    _validar_janela_comando_dominio("SYNC_COMPETENCIA", {"competencia": "12/2026"}, agora=seg_noite)
    _validar_janela_comando_dominio("SYNC_COMPETENCIA", {"competencia": "12/2026"}, agora=sabado)


def test_cdc_aplica_cooldown_para_concluidos_e_ignora_competencia_antiga(db):
    from app.core.timezone import para_brasilia
    from app.models.dominio import DominioAgente, DominioComando
    from app.models.tenant import Tenant
    from app.services.dominio.cdc_service import processar_cdc_deltas

    tenant = Tenant(razao_social="CDC Cooldown", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()
    agente = DominioAgente(tenant_id=tenant.id, nome="JP01-CD", status="ONLINE")
    db.add(agente)
    db.flush()

    agora = para_brasilia(datetime(2026, 12, 17, 9, 30, 0))
    # Comando já CONCLUIDO há 5 minutos deve impedir novo enqueue dentro do cooldown de 60 min
    cmd_recente = DominioComando(
        tenant_id=tenant.id,
        agente_id=agente.id,
        comando="SYNC_CADASTRO",
        status="CONCLUIDO",
        criado_em=para_brasilia(datetime(2026, 12, 17, 9, 25, 0)),
    )
    db.add(cmd_recente)
    db.flush()

    res = processar_cdc_deltas(
        db,
        tenant_id=tenant.id,
        agente_id=agente.id,
        records=[
            {"sequencial": 1, "table_id": 1000, "codi_emp": 10, "data_hora": "2026-12-17 09:00:00"},
            {"sequencial": 2, "table_id": 2056, "codi_emp": 10, "data_hora": "2021-09-15 10:00:00"},
        ],
        settle_minutes=10,
        now_br=agora,
    )
    assert res["comandos_criados"] == 0
    assert res["competencias"] == []
