"""
Testes unitários para proteção operacional do JP Domínio Sync Agent:
- Janela de horário comercial vs. noturno/fim de semana
- Circuit breaker por latência elevada ou erro no Sybase
- Throttle entre consultas pesadas
- Bloqueio read-only na camada do SybaseReader e diferimento no DominioSyncRunner
"""
import os
import uuid
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest

from agent_dominio.cloud_client import DominioCloudClient
from agent_dominio.local_spooler import LocalSpooler
from agent_dominio.safety_guard import SybaseSafetyGuard, _BRT
from agent_dominio.sybase_reader import SybaseReader
from agent_dominio.sync_runner import DominioSyncRunner


def test_janela_comercial_bloqueia_pesada_e_libera_noite_fds():
    guard = SybaseSafetyGuard()
    # Segunda-feira 10:00 BRT -> horário comercial (pesada bloqueada)
    seg_manha = datetime(2026, 12, 14, 10, 0, tzinfo=_BRT)
    assert guard.is_heavy_window_open(seg_manha) is False

    # Segunda-feira 19:00 BRT -> janela noturna (pesada liberada)
    seg_noite = datetime(2026, 12, 14, 19, 0, tzinfo=_BRT)
    assert guard.is_heavy_window_open(seg_noite) is True

    # Sábado 10:00 BRT -> fim de semana (pesada liberada)
    sabado = datetime(2026, 12, 19, 10, 0, tzinfo=_BRT)
    assert guard.is_heavy_window_open(sabado) is True


def test_circuit_breaker_e_throttle():
    pausas = []
    guard = SybaseSafetyGuard(
        max_latency_ms=800,
        cooldown_seconds=300,
        throttle_seconds=0.75,
        sleep_fn=lambda s: pausas.append(s),
    )
    agora = datetime(2026, 12, 14, 20, 0, tzinfo=_BRT)
    assert guard.record_health("OK", 150, now=agora) is True
    assert guard.is_circuit_open(now=agora) is False

    # Latência acima do teto abre circuit breaker por 300s
    assert guard.record_health("OK", 950, now=agora) is False
    assert guard.is_circuit_open(now=agora + timedelta(seconds=100)) is True
    assert guard.is_circuit_open(now=agora + timedelta(seconds=301)) is False

    guard.throttle()
    assert pausas == [0.75]


def test_sybase_reader_bloqueia_query_pesada_no_expediente_e_circuit_aberto(monkeypatch):
    mock_conn = MagicMock()
    guard = SybaseSafetyGuard(allow_heavy_anytime=False)
    monkeypatch.setattr(guard, "is_heavy_window_open", lambda now=None: False)

    reader = SybaseReader(connection_factory=lambda: mock_conn, safety_guard=guard)
    with pytest.raises(RuntimeError, match="horário comercial"):
        reader.execute_query("Q04_FISCAL_RESUMO_TRIBUTARIO", (1, "2026-12-01", "2026-12-31"))

    # Mesmo fora do horário, circuit breaker aberto bloqueia
    monkeypatch.setattr(guard, "is_heavy_window_open", lambda now=None: True)
    guard.record_health("ERRO", None)
    with pytest.raises(RuntimeError, match="Circuit breaker"):
        reader.execute_query("Q04_FISCAL_RESUMO_TRIBUTARIO", (1, "2026-12-01", "2026-12-31"))


def test_sync_runner_suspende_cdc_em_circuit_aberto_e_difere_comando_pesado(tmp_path, monkeypatch):
    spooler = LocalSpooler(os.path.join(str(tmp_path), "spool.db"))

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = ("17.0.11.7312",)
    mock_conn = MagicMock()
    mock_conn.cursor.return_value = mock_cursor

    guard = SybaseSafetyGuard(max_latency_ms=100)
    monkeypatch.setattr(guard, "is_heavy_window_open", lambda now=None: False)

    reader = SybaseReader(connection_factory=lambda: mock_conn, safety_guard=guard)
    # Simula latência alta (>100ms) no health check
    monkeypatch.setattr(reader, "check_health", lambda: ("OK", 950, "17.0.11.7312"))

    mock_http = MagicMock()
    resp_hb = MagicMock()
    resp_hb.json.return_value = {
        "comandos_pendentes": [{"id": "cmd-1", "comando": "SYNC_COMPETENCIA"}]
    }
    resp_ack = MagicMock()
    resp_ack.json.return_value = {"ok": True}
    mock_http.post.side_effect = [resp_hb, resp_ack]

    client = DominioCloudClient(
        base_url="https://app.example.com",
        agent_id=str(uuid.uuid4()),
        hmac_secret="segredo",
        http_client=mock_http,
    )
    runner = DominioSyncRunner(reader=reader, spooler=spooler, client=client, safety_guard=guard)
    res = runner.run_cycle()

    assert res["circuit_open"] is True
    assert res["heavy_window_open"] is False
    assert res["lotes_enviados"] == 0
    # Nenhuma query CDC ou pesada foi executada no cursor
    assert mock_cursor.execute.call_count == 0


def test_dominio_hub_renderiza_para_admin(client):
    from app.api.deps import require_login
    from app.main import app
    from app.models.usuario import Usuario

    original_override = app.dependency_overrides.get(require_login)
    try:
        app.dependency_overrides[require_login] = lambda: Usuario(
            id=uuid.uuid4(),
            tenant_id=uuid.uuid4(),
            email="admin@janiopontes.com.br",
            nome="Admin Teste",
            ativo=True,
            nivel="ADMIN",
        )
        r = client.get("/dominio-hub")
        assert r.status_code == 200
        assert "Hub Domínio" in r.text or "dominio" in r.text.lower()
    finally:
        if original_override is not None:
            app.dependency_overrides[require_login] = original_override
        else:
            app.dependency_overrides.pop(require_login, None)
