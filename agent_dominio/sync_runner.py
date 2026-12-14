"""
Orquestrador de ciclo de sincronização do JP Domínio Sync Agent.
"""
import json
import socket
import uuid
from typing import Any, Dict, List, Optional

from agent_dominio import __version__
from agent_dominio.cloud_client import DominioCloudClient
from agent_dominio.local_spooler import LocalSpooler
from agent_dominio.safety_guard import SybaseSafetyGuard
from agent_dominio.sybase_reader import SybaseReader


class DominioSyncRunner:
    """Executa ciclos de heartbeat, coleta CDC/comandos e drenagem do spooler."""

    def __init__(
        self,
        *,
        reader: SybaseReader,
        spooler: LocalSpooler,
        client: DominioCloudClient,
        hostname: str = "",
        safety_guard: Optional[SybaseSafetyGuard] = None,
    ):
        self.reader = reader
        self.spooler = spooler
        self.client = client
        self.hostname = hostname or socket.gethostname()
        self.safety_guard = safety_guard or getattr(reader, "safety_guard", None) or SybaseSafetyGuard()
        if getattr(self.reader, "safety_guard", None) is None:
            self.reader.safety_guard = self.safety_guard

    def run_cycle(self) -> Dict[str, Any]:
        """Executa 1 ciclo completo de sincronização com tolerância a falhas."""
        status_sybase = "OK"
        latencia_ms = None
        versao_sybase = None
        try:
            status_sybase, latencia_ms, versao_sybase = self.reader.check_health()
        except Exception:
            status_sybase = "ERRO"

        saudavel = self.safety_guard.record_health(status_sybase, latencia_ms)
        circuit_open = not saudavel or self.safety_guard.is_circuit_open()

        ultimo_seq = int(self.spooler.get_watermark("ultimo_seq_audados", "0"))
        fila_pendente = self.spooler.count_pending()

        hb = self.client.send_heartbeat(
            hostname=self.hostname,
            versao_agente=__version__,
            versao_sybase=versao_sybase,
            status_sybase=status_sybase,
            latencia_ms=latencia_ms,
            ultimo_seq_audados=ultimo_seq,
            fila_spooler=fila_pendente,
        )

        comandos = hb.get("comandos_pendentes", [])
        for cmd in comandos:
            self._handle_command(cmd)

        if status_sybase == "OK" and not circuit_open:
            self._poll_cdc_deltas(ultimo_seq)

        enviados = self.flush_spooler()
        return {
            "status_sybase": status_sybase,
            "latencia_ms": latencia_ms,
            "circuit_open": circuit_open,
            "heavy_window_open": self.safety_guard.is_heavy_window_open(),
            "comandos_executados": len(comandos),
            "lotes_enviados": enviados,
        }

    def _poll_cdc_deltas(self, ultimo_seq: int) -> None:
        rows, elapsed_ms = self.reader.execute_query("Q01_CDC_AUDADOS_DELTAS", (ultimo_seq,))
        if not rows:
            return
        max_seq = max(int(r.get("sequencial", ultimo_seq)) for r in rows)
        self.spooler.enqueue_batch(
            query_id="Q01_CDC_AUDADOS_DELTAS",
            records=rows,
            batch_uuid=str(uuid.uuid4()),
        )
        self.spooler.set_watermark("ultimo_seq_audados", str(max_seq))

    def _handle_command(self, cmd: Dict[str, Any]) -> None:
        cmd_id = str(cmd["id"])
        nome = cmd["comando"]
        try:
            if nome == "SYNC_CADASTRO":
                if self.safety_guard.is_circuit_open():
                    self.client.ack_command(
                        cmd_id,
                        status="ERRO",
                        erro_mensagem="Circuit breaker aberto: Sybase sob latência elevada/erro.",
                    )
                    return
                rows, elapsed_ms = self.reader.execute_query("Q02_EMPRESAS_CADASTRO_REGIME")
                self._enqueue_in_chunks("Q02_EMPRESAS_CADASTRO_REGIME", rows, chunk_size=250)
                self.client.ack_command(cmd_id, status="CONCLUIDO", resultado={"registros": len(rows), "tempo_ms": elapsed_ms})
            elif nome == "DIAGNOSTICO_SAUDE":
                st, lat, ver = self.reader.check_health()
                self.client.ack_command(cmd_id, status="CONCLUIDO", resultado={"status_sybase": st, "latencia_ms": lat, "versao": ver})
            elif nome in ("SYNC_COMPETENCIA", "RECONCILIAR_PARTICAO"):
                if self.safety_guard.is_circuit_open() or not self.safety_guard.is_heavy_window_open():
                    self.client.ack_command(
                        cmd_id,
                        status="CONCLUIDO",
                        resultado={"deferred": True, "motivo": "Proteção operacional ativa (janela comercial ou circuit breaker)."},
                    )
                    return
                self.client.ack_command(cmd_id, status="CONCLUIDO", resultado={"info": f"Comando {nome} agendado para Marco 2+."})
            else:
                self.client.ack_command(cmd_id, status="CONCLUIDO", resultado={"info": f"Comando {nome} agendado para Marco 2+."})
        except Exception as exc:
            self.client.ack_command(cmd_id, status="ERRO", erro_mensagem=str(exc))

    def _enqueue_in_chunks(self, query_id: str, rows: List[Dict[str, Any]], chunk_size: int = 250) -> None:
        for idx in range(0, len(rows), chunk_size):
            chunk = rows[idx : idx + chunk_size]
            self.spooler.enqueue_batch(query_id=query_id, records=chunk)

    def flush_spooler(self, limit: int = 20) -> int:
        enviados = 0
        for lote in self.spooler.list_pending_batches(limit=limit):
            try:
                records = json.loads(lote["payload_json"])
                self.client.push_batch(
                    batch_uuid=lote["batch_uuid"],
                    query_id=lote["query_id"],
                    records=records,
                    competencia=lote.get("competencia"),
                    particao_hash=lote.get("particao_hash"),
                )
                self.spooler.mark_sent(lote["batch_uuid"])
                enviados += 1
            except Exception as exc:
                self.spooler.mark_failed_attempt(lote["batch_uuid"], str(exc))
        return enviados
