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


def test_sync_competencia_executa_q03_a_q07_na_janela_noturna_com_throttle(tmp_path, monkeypatch):
    spooler = LocalSpooler(os.path.join(str(tmp_path), "spool.db"))
    pausas = []
    guard = SybaseSafetyGuard(throttle_seconds=0.5, sleep_fn=lambda s: pausas.append(s))
    monkeypatch.setattr(guard, "is_heavy_window_open", lambda now=None: True)

    reader = SybaseReader(connection_factory=MagicMock(), safety_guard=guard)
    monkeypatch.setattr(reader, "check_health", lambda: ("OK", 50, "17.0.11.7312"))

    chamadas = []

    def fake_execute_query(query_id, params=()):
        chamadas.append((query_id, params))
        if query_id == "Q01_CDC_AUDADOS_DELTAS":
            return [], 5
        if query_id == "Q03_SINAIS_COMPETENCIA":
            return [
                {"codi_emp": 10, "qtd_entradas": 2, "qtd_saidas": 5, "qtd_servicos": 0, "qtd_folha": 3},
                {"codi_emp": 20, "qtd_entradas": 0, "qtd_saidas": 0, "qtd_servicos": 0, "qtd_folha": 0},
            ], 20
        return [{"codi_emp": params[0], "valor": 100}], 10

    monkeypatch.setattr(reader, "execute_query", fake_execute_query)

    client = MagicMock(spec=DominioCloudClient)
    client.send_heartbeat.return_value = {
        "comandos_pendentes": [
            {"id": "cmd-comp", "comando": "SYNC_COMPETENCIA", "parametros": {"competencia": "11/2026"}}
        ]
    }
    runner = DominioSyncRunner(reader=reader, spooler=spooler, client=client, safety_guard=guard)
    res = runner.run_cycle()

    assert res["comandos_executados"] == 1
    assert res["heavy_window_open"] is True
    # Empresa 10: Q04, Q09, Q13, Q10, Q05, Q12, Q18, Q06, Q07, Q14-Q17 (13); Empresa 20: Q05, Q12, Q18, Q06, Q14-Q17 (8)
    qids = [c[0] for c in chamadas]
    assert "Q03_SINAIS_COMPETENCIA" in qids
    assert qids.count("Q04_FISCAL_RESUMO_TRIBUTARIO") == 1
    assert qids.count("Q09_FISCAL_DOCS_AUDITORIA") == 1
    assert qids.count("Q13_FISCAL_PRODUTOS_ST") == 1
    assert qids.count("Q10_FISCAL_CANCELADAS_DENEGADAS") == 1
    assert qids.count("Q05_APURACOES_GUIAS") == 2
    assert qids.count("Q12_ICMS_SALDO_CREDOR_ANTERIOR") == 2
    assert qids.count("Q18_ICMS_AJUSTES_APURACAO") == 2
    assert qids.count("Q06_CONTABIL_SALDOS_MES") == 2
    assert qids.count("Q07_FOLHA_AGREGADA_MES") == 1
    assert qids.count("Q14_SIMPLES_APURACAO_MENSAL") == 2
    assert qids.count("Q15_SIMPLES_RBT12_ANTERIOR") == 2
    assert qids.count("Q16_SIMPLES_FOLHA_ANTERIOR") == 2
    assert qids.count("Q17_SIMPLES_MONOFASICO") == 2
    assert len(pausas) == 21

    # Garante que todos os lotes foram enviados com competencia="11/2026"
    competencias_enviadas = {call.kwargs["competencia"] for call in client.push_batch.call_args_list}
    assert competencias_enviadas == {"11/2026"}
    ack_kwargs = client.ack_command.call_args.kwargs
    assert ack_kwargs["status"] == "CONCLUIDO"
    assert ack_kwargs["resultado"]["empresas_processadas"] == 2
    assert ack_kwargs["resultado"]["interrompido_seguranca"] is False


def test_sync_competencia_filtra_codi_emp_e_para_se_circuit_abrir(tmp_path, monkeypatch):
    spooler = LocalSpooler(os.path.join(str(tmp_path), "spool.db"))
    guard = SybaseSafetyGuard(throttle_seconds=0)
    monkeypatch.setattr(guard, "is_heavy_window_open", lambda now=None: True)

    reader = SybaseReader(connection_factory=MagicMock(), safety_guard=guard)
    monkeypatch.setattr(reader, "check_health", lambda: ("OK", 50, "17.0.11.7312"))

    def fake_execute_query(query_id, params=()):
        if query_id == "Q03_SINAIS_COMPETENCIA":
            return [
                {"codi_emp": 10, "qtd_saidas": 1, "qtd_folha": 0},
                {"codi_emp": 20, "qtd_saidas": 1, "qtd_folha": 0},
            ], 15
        if query_id == "Q01_CDC_AUDADOS_DELTAS":
            return [], 5
        # Abre circuit breaker durante a primeira empresa
        guard.record_health("ERRO", None)
        return [], 10

    monkeypatch.setattr(reader, "execute_query", fake_execute_query)

    client = MagicMock(spec=DominioCloudClient)
    client.send_heartbeat.return_value = {
        "comandos_pendentes": [
            {"id": "cmd-2", "comando": "SYNC_COMPETENCIA", "parametros": {"competencia": "2026-11", "codi_emp": 10}}
        ]
    }
    runner = DominioSyncRunner(reader=reader, spooler=spooler, client=client, safety_guard=guard)
    res = runner.run_cycle()

    assert res["comandos_executados"] == 1
    ack_kwargs = client.ack_command.call_args.kwargs
    assert ack_kwargs["resultado"]["competencia"] == "11/2026"
    assert ack_kwargs["resultado"]["sinais"] == 1
    assert ack_kwargs["resultado"]["empresas_processadas"] == 1


def test_previa_sync_competencia_roda_apenas_q03_sem_enviar_lotes(tmp_path, monkeypatch):
    spooler = LocalSpooler(os.path.join(str(tmp_path), "spool.db"))
    guard = SybaseSafetyGuard(throttle_seconds=0)
    monkeypatch.setattr(guard, "is_heavy_window_open", lambda now=None: True)

    reader = SybaseReader(connection_factory=MagicMock(), safety_guard=guard)
    monkeypatch.setattr(reader, "check_health", lambda: ("OK", 42, "17.0.11.7312"))
    monkeypatch.setattr(reader, "check_active_connections", lambda: 14)

    chamadas = []

    def fake_execute_query(query_id, params=()):
        chamadas.append(query_id)
        if query_id == "Q03_SINAIS_COMPETENCIA":
            return [
                {"codi_emp": 10, "qtd_entradas": 4, "qtd_saidas": 8, "qtd_servicos": 1, "qtd_folha": 5},
                {"codi_emp": 20, "qtd_entradas": 1, "qtd_saidas": 0, "qtd_servicos": 0, "qtd_folha": 0},
            ], 25
        return [], 5

    monkeypatch.setattr(reader, "execute_query", fake_execute_query)

    client = MagicMock(spec=DominioCloudClient)
    client.send_heartbeat.return_value = {
        "comandos_pendentes": [
            {"id": "cmd-prev", "comando": "PREVIA_SYNC_COMPETENCIA", "parametros": {"competencia": "11/2026"}}
        ]
    }
    runner = DominioSyncRunner(reader=reader, spooler=spooler, client=client, safety_guard=guard)
    res = runner.run_cycle()

    assert res["comandos_executados"] == 1
    assert res["lotes_enviados"] == 0
    assert "Q03_SINAIS_COMPETENCIA" in chamadas
    assert not any(q in chamadas for q in ("Q04_FISCAL_RESUMO_TRIBUTARIO", "Q05_APURACOES_GUIAS", "Q06_CONTABIL_SALDOS_MES", "Q07_FOLHA_AGREGADA_MES"))
    assert client.push_batch.call_count == 0

    ack_kwargs = client.ack_command.call_args.kwargs
    assert ack_kwargs["status"] == "CONCLUIDO"
    prev = ack_kwargs["resultado"]
    assert prev["competencia"] == "11/2026"
    assert prev["conexoes_sybase_ativas"] == 14
    assert prev["empresas_com_sinais"] == 2
    assert prev["empresas_com_saidas"] == 1
    assert prev["empresas_com_folha"] == 1
    assert prev["estimativa_queries_q04_q07"] == 6
    assert prev["amostra_top_empresas"][0]["codi_emp"] == 10


def test_diagnostico_saude_retorna_conexoes_ativas_e_schema_aceita_previa(tmp_path, monkeypatch):
    from app.schemas.dominio import ComandoCreateRequest

    req = ComandoCreateRequest(
        agente_id=uuid.uuid4(),
        comando="PREVIA_SYNC_COMPETENCIA",
        parametros={"competencia": "11/2026"},
    )
    assert req.comando == "PREVIA_SYNC_COMPETENCIA"

    spooler = LocalSpooler(os.path.join(str(tmp_path), "spool.db"))
    guard = SybaseSafetyGuard(throttle_seconds=0)
    monkeypatch.setattr(guard, "is_heavy_window_open", lambda now=None: False)

    reader = SybaseReader(connection_factory=MagicMock(), safety_guard=guard)
    monkeypatch.setattr(reader, "check_health", lambda: ("OK", 35, "17.0.11.7312"))
    monkeypatch.setattr(reader, "check_active_connections", lambda: 9)
    monkeypatch.setattr(reader, "execute_query", lambda qid, params=(): ([], 5))

    client = MagicMock(spec=DominioCloudClient)
    client.send_heartbeat.return_value = {
        "comandos_pendentes": [{"id": "cmd-saude", "comando": "DIAGNOSTICO_SAUDE"}]
    }
    runner = DominioSyncRunner(reader=reader, spooler=spooler, client=client, safety_guard=guard)
    runner.run_cycle()

    ack_kwargs = client.ack_command.call_args.kwargs
    assert ack_kwargs["status"] == "CONCLUIDO"
    assert ack_kwargs["resultado"]["conexoes_ativas"] == 9
    assert ack_kwargs["resultado"]["heavy_window_open"] is False
    assert ack_kwargs["resultado"]["circuit_open"] is False


def test_dominio_hub_filtra_competencia_e_executa_auditoria_lote(client):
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
        r_hub = client.get("/dominio-hub?competencia=11/2026")
        assert r_hub.status_code == 200
        assert "11/2026" in r_hub.text

        r_lote = client.post("/api/v1/dominio/hub/auditoria/executar-lote", json={"competencia": "11/2026"})
        assert r_lote.status_code == 200
        data = r_lote.json()
        assert data["competencia"] == "11/2026"
        assert "empresas_avaliadas" in data
    finally:
        if original_override is not None:
            app.dependency_overrides[require_login] = original_override
        else:
            app.dependency_overrides.pop(require_login, None)
