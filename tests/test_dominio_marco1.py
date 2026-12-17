"""
Testes unitários e de integração do Marco 1 (Integração Domínio Sistemas).
100% síncronos, zero chamadas HTTP/Sybase reais, < 0.50s por teste.
"""
import gzip
import json
import os
import time
import uuid
from unittest.mock import MagicMock

import pytest
from agent_dominio.cloud_client import DominioCloudClient
from agent_dominio.local_spooler import LocalSpooler
from agent_dominio.sybase_reader import SybaseReader
from agent_dominio.sync_runner import DominioSyncRunner
from app.models.cliente import Cliente
from app.models.dominio import DominioAgente, DominioComando, DominioEmpresaVinculo
from app.models.tenant import Tenant
from app.services.dominio.hmac_auth import (
    NonceReplayStore,
    compute_canonical_signature,
    verify_agent_hmac_request,
)
from app.services.dominio.vinculo_service import vincular_empresa_manual


def _make_signed_headers(secret: str, agent_id: str, method: str, path: str, body: bytes, compressed: bool = False):
    ts = str(int(time.time()))
    nonce = str(uuid.uuid4())
    sig = compute_canonical_signature(secret, method, path, ts, nonce, body)
    headers = {
        "Content-Type": "application/json",
        "X-Dominio-Agent-Id": agent_id,
        "X-Dominio-Timestamp": ts,
        "X-Dominio-Nonce": nonce,
        "X-Dominio-Signature": sig,
    }
    if compressed:
        headers["Content-Encoding"] = "gzip"
    return headers


def test_hmac_auth_valid_and_anti_replay():
    store = NonceReplayStore()
    secret = "test-secret-key"
    body = b'{"hello":"world"}'
    now = 1_700_000_000.0
    ts = str(int(now))
    nonce = "nonce-123"
    sig = compute_canonical_signature(secret, "POST", "/api/v1/dominio/heartbeat", ts, nonce, body)

    ok, _ = verify_agent_hmac_request(
        secret=secret,
        method="POST",
        path="/api/v1/dominio/heartbeat",
        timestamp_str=ts,
        nonce=nonce,
        signature_hex=sig,
        body_bytes=body,
        agent_id="ag-1",
        now_ts=now,
        nonce_store=store,
    )
    assert ok is True

    # Replay com mesmo nonce deve falhar
    ok_replay, reason = verify_agent_hmac_request(
        secret=secret,
        method="POST",
        path="/api/v1/dominio/heartbeat",
        timestamp_str=ts,
        nonce=nonce,
        signature_hex=sig,
        body_bytes=body,
        agent_id="ag-1",
        now_ts=now + 5,
        nonce_store=store,
    )
    assert ok_replay is False
    assert "replay" in reason.lower()

    # Timestamp expirado (>300s) deve falhar
    ok_old, reason_old = verify_agent_hmac_request(
        secret=secret,
        method="POST",
        path="/api/v1/dominio/heartbeat",
        timestamp_str=ts,
        nonce="nonce-456",
        signature_hex=sig,
        body_bytes=body,
        agent_id="ag-1",
        now_ts=now + 400,
        nonce_store=store,
    )
    assert ok_old is False
    assert "tolerância" in reason_old.lower()


def test_agent_heartbeat_ingest_gzip_idempotente_e_vinculo(db, client, monkeypatch):
    monkeypatch.setenv("DOMINIO_AGENT_HMAC_SECRET", "segredo-marco-1")
    tenant = Tenant(razao_social="Escritorio Teste", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    cliente = Cliente(
        tenant_id=tenant.id,
        cliente="Empresa Alpha LTDA",
        cnpj="12.345.678/0001-90",
        status="ATIVO",
    )
    db.add(cliente)
    db.flush()

    agente = DominioAgente(tenant_id=tenant.id, nome="Agent-Test", status="OFFLINE")
    db.add(agente)
    db.flush()

    cmd = DominioComando(
        tenant_id=tenant.id,
        agente_id=agente.id,
        comando="SYNC_CADASTRO",
        status="PENDENTE",
    )
    db.add(cmd)
    db.commit()

    # 1) Heartbeat recebe comando pendente
    hb_body = json.dumps({"hostname": "dmcontabil", "status_sybase": "OK", "latencia_ms": 12}).encode("utf-8")
    hb_headers = _make_signed_headers("segredo-marco-1", str(agente.id), "POST", "/api/v1/dominio/heartbeat", hb_body)
    resp_hb = client.post("/api/v1/dominio/heartbeat", content=hb_body, headers=hb_headers)
    assert resp_hb.status_code == 200
    data_hb = resp_hb.json()
    assert len(data_hb["comandos_pendentes"]) == 1
    assert data_hb["comandos_pendentes"][0]["comando"] == "SYNC_CADASTRO"

    # 2) Ingestão Gzip Q02 com auto-vínculo por CNPJ e idempotência
    batch_id = str(uuid.uuid4())
    ingest_payload = {
        "batch_uuid": batch_id,
        "query_id": "Q02_EMPRESAS_CADASTRO_REGIME",
        "records": [
            {
                "codi_emp": 101,
                "nome_emp": "Empresa Alpha LTDA",
                "cgce_emp": "12345678000190",
                "stat_emp": "A",
                "regime_dominio": "SIMPLES",
            }
        ],
    }
    gz_body = gzip.compress(json.dumps(ingest_payload).encode("utf-8"))
    in_headers = _make_signed_headers("segredo-marco-1", str(agente.id), "POST", "/api/v1/dominio/ingest", gz_body, compressed=True)
    resp_in = client.post("/api/v1/dominio/ingest", content=gz_body, headers=in_headers)
    assert resp_in.status_code == 202
    assert resp_in.json()["idempotent_replay"] is False
    assert resp_in.json()["accepted_count"] == 1

    # Replay idempotente com mesmo batch_uuid
    in_headers_2 = _make_signed_headers("segredo-marco-1", str(agente.id), "POST", "/api/v1/dominio/ingest", gz_body, compressed=True)
    resp_replay = client.post("/api/v1/dominio/ingest", content=gz_body, headers=in_headers_2)
    assert resp_replay.status_code == 202
    assert resp_replay.json()["idempotent_replay"] is True

    # Verifica vínculo criado
    vinculo = db.query(DominioEmpresaVinculo).filter_by(tenant_id=tenant.id, codi_emp=101).first()
    assert vinculo is not None
    assert vinculo.cliente_id == cliente.id

    # 3) Ack do comando
    ack_body = json.dumps({"status": "CONCLUIDO", "resultado": {"registros": 1}}).encode("utf-8")
    ack_path = f"/api/v1/dominio/commands/{cmd.id}/ack"
    ack_headers = _make_signed_headers("segredo-marco-1", str(agente.id), "POST", ack_path, ack_body)
    resp_ack = client.post(ack_path, content=ack_body, headers=ack_headers)
    assert resp_ack.status_code == 200
    assert resp_ack.json()["status"] == "CONCLUIDO"

    # 4) Validação de divergência de CNPJ no vínculo manual
    with pytest.raises(ValueError, match="Divergência de CNPJ"):
        vincular_empresa_manual(
            db,
            tenant_id=tenant.id,
            cliente_id=cliente.id,
            codi_emp=202,
            cnpj_dominio="99.999.999/0001-99",
        )


def test_local_spooler_sybase_reader_e_sync_runner(tmp_path):
    spool_db = os.path.join(str(tmp_path), "spool.db")
    spooler = LocalSpooler(spool_db)
    assert spooler.get_watermark("ultimo_seq_audados") == "0"

    # Mock conexão Sybase (zero acesso real)
    mock_cursor = MagicMock()
    mock_cursor.description = [("sequencial",), ("table_id",), ("codi_emp",)]
    mock_cursor.fetchone.return_value = ("17.0.11.7312",)
    mock_cursor.fetchall.return_value = [(10, 2049, 1)]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value = mock_cursor

    reader = SybaseReader(connection_factory=lambda: mock_conn)
    with pytest.raises(ValueError, match="allowlist"):
        reader.execute_query("DROP_ALL")

    mock_http = MagicMock()
    resp_hb = MagicMock()
    resp_hb.json.return_value = {"comandos_pendentes": []}
    resp_in = MagicMock()
    resp_in.json.return_value = {"idempotent_replay": False}
    mock_http.post.side_effect = [resp_hb, resp_in]

    client = DominioCloudClient(
        base_url="https://app.example.com",
        agent_id=str(uuid.uuid4()),
        hmac_secret="segredo",
        http_client=mock_http,
    )
    runner = DominioSyncRunner(reader=reader, spooler=spooler, client=client, hostname="JP01")
    result = runner.run_cycle()

    assert result["status_sybase"] == "OK"
    assert result["lotes_enviados"] == 1
    assert spooler.get_watermark("ultimo_seq_audados") == "10"
    assert spooler.count_pending() == 0
    # Garante que ISOLATION_LEVEL = 0 foi aplicado e ReadOnly=YES está na string ODBC
    executed_sqls = [c.args[0] for c in mock_cursor.execute.call_args_list]
    assert any("ISOLATION_LEVEL = 0" in s for s in executed_sqls)
    assert "ReadOnly=YES;" in reader.build_connection_string()


def test_monitoramento_agente_offline_e_lote_pendente_30min(db, client):
    from datetime import datetime, timedelta
    from app.core.timezone import BRT
    from app.models.dominio import DominioSyncLote
    from app.services.dominio.monitoring_service import verificar_saude_dominio

    # Sexta-feira 14:00 BRT (em expediente)
    agora_expediente = datetime(2026, 12, 11, 14, 0, tzinfo=BRT)

    tenant = Tenant(razao_social="Monitor Teste", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    agente = DominioAgente(
        tenant_id=tenant.id,
        nome="Agent-Monitor",
        status="ONLINE",
        ultimo_heartbeat_em=agora_expediente - timedelta(minutes=25),
    )
    db.add(agente)
    db.flush()

    lote = DominioSyncLote(
        tenant_id=tenant.id,
        agente_id=agente.id,
        batch_uuid=uuid.uuid4(),
        query_id="Q01_CDC_AUDADOS_DELTAS",
        qtd_registros=5,
        status="PENDENTE",
        criado_em=agora_expediente - timedelta(minutes=45),
    )
    db.add(lote)
    db.commit()

    res = verificar_saude_dominio(db, tenant_id=tenant.id, now_br=agora_expediente)
    assert res["status_geral"] == "ALERTA"
    assert res["em_expediente"] is True
    assert len(res["agentes_offline"]) == 1
    assert len(res["lotes_atrasados"]) == 1
    assert res["lotes_atrasados"][0]["minutos_pendente"] >= 45

    resp = client.post("/api/v1/dominio/monitor/check-health")
    assert resp.status_code == 200
    assert "status_geral" in resp.json()


def test_lote_vazio_processado_automaticamente_ingestao_e_monitoramento(db):
    from datetime import datetime, timedelta, timezone
    from app.core.timezone import BRT
    from app.models.dominio import DominioSyncLote
    from app.schemas.dominio import IngestRequest
    from app.services.dominio.ingestion_service import ingerir_lote
    from app.services.dominio.monitoring_service import verificar_saude_dominio

    agora_expediente = datetime(2026, 12, 11, 14, 0, tzinfo=BRT)

    tenant = Tenant(razao_social="Lote Vazio Teste", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    agente = DominioAgente(
        tenant_id=tenant.id,
        nome="Agent-Vazio",
        status="ONLINE",
        ultimo_heartbeat_em=(agora_expediente - timedelta(minutes=2)).astimezone(timezone.utc),
    )
    db.add(agente)
    db.flush()

    lote_novo, duplicado = ingerir_lote(
        db,
        agente,
        IngestRequest(
            batch_uuid=uuid.uuid4(),
            query_id="Q10_FISCAL_CANCELADAS_DENEGADAS",
            competencia="12/2026",
            records=[],
        ),
    )
    assert duplicado is False
    assert lote_novo.status == "PROCESSADO"
    assert lote_novo.processado_em is not None

    lote_legado_vazio = DominioSyncLote(
        tenant_id=tenant.id,
        agente_id=agente.id,
        batch_uuid=uuid.uuid4(),
        query_id="Q01_CDC_AUDADOS_DELTAS",
        qtd_registros=0,
        status="PENDENTE",
        criado_em=agora_expediente - timedelta(minutes=60),
    )
    db.add(lote_legado_vazio)
    db.commit()

    res = verificar_saude_dominio(db, tenant_id=tenant.id, now_br=agora_expediente)
    db.refresh(lote_legado_vazio)
    assert res["status_geral"] == "SAUDAVEL"
    assert res["lotes_atrasados"] == []
    assert lote_legado_vazio.status == "PROCESSADO"
    assert lote_legado_vazio.processado_em is not None
