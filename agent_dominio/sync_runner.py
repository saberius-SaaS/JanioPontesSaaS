"""
Orquestrador de ciclo de sincronização do JP Domínio Sync Agent.
"""
import calendar
from datetime import datetime
import json
import socket
import uuid
from typing import Any, Dict, List, Optional, Tuple

from agent_dominio import __version__
from agent_dominio.cloud_client import DominioCloudClient
from agent_dominio.local_spooler import LocalSpooler
from agent_dominio.safety_guard import SybaseSafetyGuard, now_brt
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
        bootstrap_cdc_on_zero: bool = False,
    ):
        self.reader = reader
        self.spooler = spooler
        self.client = client
        self.hostname = hostname or socket.gethostname()
        self.bootstrap_cdc_on_zero = bootstrap_cdc_on_zero
        self.safety_guard = safety_guard or getattr(reader, "safety_guard", None) or SybaseSafetyGuard()
        if getattr(self.reader, "safety_guard", None) is None:
            self.reader.safety_guard = self.safety_guard
        self._last_purge_date: Optional[str] = None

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
        hoje_str = now_brt().strftime("%Y-%m-%d")
        if self._last_purge_date != hoje_str and hasattr(self.spooler, "purge_sent_batches"):
            try:
                self.spooler.purge_sent_batches(retention_days=7)
            except Exception:
                pass
            self._last_purge_date = hoje_str
        return {
            "status_sybase": status_sybase,
            "latencia_ms": latencia_ms,
            "circuit_open": circuit_open,
            "heavy_window_open": self.safety_guard.is_heavy_window_open(),
            "comandos_executados": len(comandos),
            "lotes_enviados": enviados,
        }

    @staticmethod
    def _parse_data_hora_brt(raw: Any) -> Optional[datetime]:
        if raw is None:
            return None
        if isinstance(raw, datetime):
            return raw.replace(tzinfo=None)
        txt = str(raw).strip().replace("T", " ")[:19]
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(txt, fmt)
            except ValueError:
                continue
        return None

    def _poll_cdc_deltas(self, ultimo_seq: int, settle_minutes: int = 10) -> None:
        if ultimo_seq <= 0 and self.bootstrap_cdc_on_zero:
            boot_rows, _ = self.reader.execute_query("Q01B_CDC_AUDADOS_MAX_SEQ")
            max_seq = int((boot_rows[0].get("max_seq") if boot_rows else 0) or 0)
            self.spooler.set_watermark("ultimo_seq_audados", str(max_seq))
            return

        rows, _ = self.reader.execute_query("Q01_CDC_AUDADOS_DELTAS", (ultimo_seq,))
        if not rows:
            return

        agora_naive = now_brt().replace(tzinfo=None)
        settled_rows: List[Dict[str, Any]] = []
        for row in rows:
            dt_ev = self._parse_data_hora_brt(row.get("data_hora"))
            if dt_ev is not None and (agora_naive - dt_ev).total_seconds() < (settle_minutes * 60):
                # Para na primeira linha ainda dentro da Settle Window para não pular sequenciais
                break
            settled_rows.append(row)

        if not settled_rows:
            return

        max_seq = max(int(r.get("sequencial", ultimo_seq)) for r in settled_rows)
        self.spooler.enqueue_batch(
            query_id="Q01_CDC_AUDADOS_DELTAS",
            records=settled_rows,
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
                conexoes = self._safe_active_connections()
                self.client.ack_command(
                    cmd_id,
                    status="CONCLUIDO",
                    resultado={
                        "status_sybase": st,
                        "latencia_ms": lat,
                        "versao": ver,
                        "conexoes_ativas": conexoes,
                        "heavy_window_open": self.safety_guard.is_heavy_window_open(),
                        "circuit_open": self.safety_guard.is_circuit_open(),
                    },
                )
            elif nome == "PREVIA_SYNC_COMPETENCIA":
                params = cmd.get("parametros") or {}
                single_codi = self._extract_single_codi_emp(params)
                circuit_open = self.safety_guard.is_circuit_open()
                heavy_open = self.safety_guard.is_heavy_window_open()
                if circuit_open or (not heavy_open and single_codi is None):
                    motivo_detalhe = (
                        "circuit_open=True"
                        if circuit_open
                        else f"janela comercial sem codi_emp único (single_codi={single_codi}, params={params})"
                    )
                    self.client.ack_command(
                        cmd_id,
                        status="CONCLUIDO",
                        resultado={
                            "deferred": True,
                            "circuit_open": circuit_open,
                            "heavy_window_open": heavy_open,
                            "single_codi_emp": single_codi,
                            "motivo": f"Proteção operacional ativa ({motivo_detalhe}).",
                        },
                    )
                    return
                previa = self._run_previa_sync_competencia(params)
                self.client.ack_command(cmd_id, status="CONCLUIDO", resultado=previa)
            elif nome == "SYNC_COMPETENCIA":
                params = cmd.get("parametros") or {}
                single_codi = self._extract_single_codi_emp(params)
                circuit_open = self.safety_guard.is_circuit_open()
                heavy_open = self.safety_guard.is_heavy_window_open()
                if circuit_open or (not heavy_open and single_codi is None):
                    motivo_detalhe = (
                        "circuit_open=True"
                        if circuit_open
                        else f"janela comercial sem codi_emp único (single_codi={single_codi}, params={params})"
                    )
                    self.client.ack_command(
                        cmd_id,
                        status="CONCLUIDO",
                        resultado={
                            "deferred": True,
                            "circuit_open": circuit_open,
                            "heavy_window_open": heavy_open,
                            "single_codi_emp": single_codi,
                            "motivo": f"Proteção operacional ativa ({motivo_detalhe}).",
                        },
                    )
                    return
                resumo = self._run_sync_competencia(params)
                self.client.ack_command(cmd_id, status="CONCLUIDO", resultado=resumo)
            elif nome == "RECONCILIAR_PARTICAO":
                if self.safety_guard.is_circuit_open() or not self.safety_guard.is_heavy_window_open():
                    self.client.ack_command(
                        cmd_id,
                        status="CONCLUIDO",
                        resultado={"deferred": True, "motivo": "Proteção operacional ativa (janela comercial ou circuit breaker)."},
                    )
                    return
                resumo = self._run_reconciliar_particao(cmd.get("parametros") or {})
                self.client.ack_command(cmd_id, status="CONCLUIDO", resultado=resumo)
            elif nome == "CARGA_ENTRADA_ST_6M":
                params = cmd.get("parametros") or {}
                single_codi = self._extract_single_codi_emp(params)
                if self.safety_guard.is_circuit_open() or (
                    not self.safety_guard.is_heavy_window_open() and single_codi is None
                ):
                    self.client.ack_command(
                        cmd_id,
                        status="CONCLUIDO",
                        resultado={"deferred": True, "motivo": "Proteção operacional ativa (janela comercial sem codi_emp único)."},
                    )
                    return
                resumo = self._run_carga_entrada_st_6m(params)
                self.client.ack_command(cmd_id, status="CONCLUIDO", resultado=resumo)
            else:
                self.client.ack_command(
                    cmd_id,
                    status="ERRO",
                    erro_mensagem=f"Comando desconhecido ou não suportado: {nome}",
                )
        except Exception as exc:
            self.client.ack_command(cmd_id, status="ERRO", erro_mensagem=str(exc))

    def _run_reconciliar_particao(self, parametros: Dict[str, Any]) -> Dict[str, Any]:
        """Executa Q08_CHECK_PARTICAO_HASH para empresas com saídas na competência."""
        comp_str, data_ini, data_fim = self._parse_competencia(parametros)
        filtro_codi = parametros.get("codi_emp")
        sinais, _ = self.reader.execute_query(
            "Q03_SINAIS_COMPETENCIA",
            (data_ini, data_fim, data_ini, data_fim, data_ini, data_fim, data_ini),
        )
        codis = [
            int(s["codi_emp"])
            for s in sinais
            if int(s.get("qtd_saidas") or 0) > 0
            and (filtro_codi is None or int(s["codi_emp"]) == int(filtro_codi))
        ]
        hashes: List[Dict[str, Any]] = []
        for codi in codis:
            rows, _ = self.reader.execute_query("Q08_CHECK_PARTICAO_HASH", (codi, data_ini, data_fim))
            hashes.extend(rows)
        if hashes:
            self._enqueue_in_chunks("Q08_CHECK_PARTICAO_HASH", hashes, competencia=comp_str, chunk_size=250)
        return {"competencia": comp_str, "empresas_verificadas": len(codis), "registros_hash": len(hashes)}

    @staticmethod
    def _parse_competencia(parametros: Dict[str, Any]) -> Tuple[str, str, str]:
        """Normaliza competência (MM/YYYY ou YYYY-MM) em (MM/YYYY, data_ini, data_fim)."""
        raw = str(parametros.get("competencia") or "").strip()
        if "/" in raw and len(raw.split("/")) == 2:
            mm_s, yyyy_s = raw.split("/", 1)
            mes, ano = int(mm_s), int(yyyy_s)
        elif "-" in raw and len(raw.split("-")) == 2:
            yyyy_s, mm_s = raw.split("-", 1)
            ano, mes = int(yyyy_s), int(mm_s)
        else:
            dt = now_brt()
            ano, mes = dt.year, dt.month
        ultimo_dia = calendar.monthrange(ano, mes)[1]
        return f"{mes:02d}/{ano}", f"{ano:04d}-{mes:02d}-01", f"{ano:04d}-{mes:02d}-{ultimo_dia:02d}"

    def _safe_active_connections(self) -> Optional[int]:
        probe = getattr(self.reader, "check_active_connections", None)
        if not callable(probe):
            return None
        try:
            return probe()
        except Exception:
            return None

    @staticmethod
    def _extract_single_codi_emp(parametros: Dict[str, Any]) -> Optional[int]:
        """Retorna codi_emp inteiro positivo somente quando houver uma única empresa selecionada."""
        if parametros.get("codi_emps"):
            return None
        raw = parametros.get("codi_emp")
        if raw is None or isinstance(raw, bool):
            return None
        try:
            val = int(raw)
        except (TypeError, ValueError):
            return None
        return val if val > 0 else None

    def _exec_reader_query(
        self,
        query_id: str,
        params: Tuple[Any, ...],
        *,
        allow_business_hours: bool = False,
        timeout_override: Optional[int] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        if allow_business_hours or timeout_override is not None:
            return self.reader.execute_query(
                query_id,
                params,
                allow_business_hours=allow_business_hours,
                timeout_override=timeout_override,
            )
        return self.reader.execute_query(query_id, params)

    def _fetch_sinais_competencia(
        self,
        data_ini: str,
        data_fim: str,
        single_codi_emp: Optional[int],
        *,
        allow_business_hours: bool,
        timeout_override: Optional[int],
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Em horário comercial unitário usa Q03B filtrada no SQL; na janela noturna usa Q03."""
        if allow_business_hours and single_codi_emp is not None:
            return self._exec_reader_query(
                "Q03B_SINAIS_COMPETENCIA_EMPRESA",
                (
                    single_codi_emp, data_ini, data_fim,
                    single_codi_emp, data_ini, data_fim,
                    single_codi_emp, data_ini, data_fim,
                    single_codi_emp, data_ini,
                ),
                allow_business_hours=True,
                timeout_override=timeout_override,
            )
        sinais, lat = self._exec_reader_query(
            "Q03_SINAIS_COMPETENCIA",
            (data_ini, data_fim, data_ini, data_fim, data_ini, data_fim, data_ini),
        )
        if single_codi_emp is not None:
            sinais = [s for s in sinais if int(s.get("codi_emp") or 0) == single_codi_emp]
        return sinais, lat

    def _run_previa_sync_competencia(self, parametros: Dict[str, Any]) -> Dict[str, Any]:
        """Executa apenas Q03/Q03B (sem gravar lotes) para prévia de volume e uso no Hub."""
        comp_str, data_ini, data_fim = self._parse_competencia(parametros)
        filtro_codi_int = self._extract_single_codi_emp(parametros)
        allow_bh = (filtro_codi_int is not None) and (not self.safety_guard.is_heavy_window_open())
        timeout_ov = 8 if allow_bh else None

        sinais, lat_q03_ms = self._fetch_sinais_competencia(
            data_ini,
            data_fim,
            filtro_codi_int,
            allow_business_hours=allow_bh,
            timeout_override=timeout_ov,
        )

        emp_entradas = sum(1 for s in sinais if int(s.get("qtd_entradas") or 0) > 0)
        emp_saidas = sum(1 for s in sinais if int(s.get("qtd_saidas") or 0) > 0)
        emp_servicos = sum(1 for s in sinais if int(s.get("qtd_servicos") or 0) > 0)
        emp_folha = sum(1 for s in sinais if int(s.get("qtd_folha") or 0) > 0)
        estimativa_queries = emp_saidas + (2 * len(sinais)) + emp_folha

        top_empresas = sorted(
            sinais,
            key=lambda s: (
                int(s.get("qtd_entradas") or 0)
                + int(s.get("qtd_saidas") or 0)
                + int(s.get("qtd_servicos") or 0)
                + int(s.get("qtd_folha") or 0)
            ),
            reverse=True,
        )[:10]

        return {
            "competencia": comp_str,
            "codi_emp_filtro": filtro_codi_int,
            "latencia_q03_ms": lat_q03_ms,
            "conexoes_sybase_ativas": self._safe_active_connections(),
            "empresas_com_sinais": len(sinais),
            "empresas_com_entradas": emp_entradas,
            "empresas_com_saidas": emp_saidas,
            "empresas_com_servicos": emp_servicos,
            "empresas_com_folha": emp_folha,
            "estimativa_queries_q04_q07": estimativa_queries,
            "amostra_top_empresas": [
                {
                    "codi_emp": int(s["codi_emp"]),
                    "entradas": int(s.get("qtd_entradas") or 0),
                    "saidas": int(s.get("qtd_saidas") or 0),
                    "servicos": int(s.get("qtd_servicos") or 0),
                    "folha": int(s.get("qtd_folha") or 0),
                }
                for s in top_empresas
            ],
        }

    def _run_sync_competencia(self, parametros: Dict[str, Any]) -> Dict[str, Any]:
        """Executa Q03-Q12 na janela segura (ou unitário em horário comercial) com throttle e circuit breaker."""
        comp_str, data_ini, data_fim = self._parse_competencia(parametros)
        filtro_codi_int = self._extract_single_codi_emp(parametros)
        codi_emps_raw = parametros.get("codi_emps")
        codi_emps_filtro = {int(x) for x in codi_emps_raw} if codi_emps_raw else None
        allow_bh = (filtro_codi_int is not None) and (not self.safety_guard.is_heavy_window_open())
        timeout_ov = 8 if allow_bh else None

        sinais, _ = self._fetch_sinais_competencia(
            data_ini,
            data_fim,
            filtro_codi_int,
            allow_business_hours=allow_bh,
            timeout_override=timeout_ov,
        )
        if codi_emps_filtro is not None:
            sinais = [s for s in sinais if int(s.get("codi_emp") or 0) in codi_emps_filtro]
        if sinais:
            self._enqueue_in_chunks("Q03_SINAIS_COMPETENCIA", sinais, competencia=comp_str)

        empresas_processadas = 0
        empresas_com_erro: List[Dict[str, Any]] = []
        empresas_pendentes: List[int] = []
        interrompido = False
        for idx, sinal in enumerate(sinais):
            if self.safety_guard.is_circuit_open() or (
                not allow_bh and not self.safety_guard.is_heavy_window_open()
            ):
                interrompido = True
                empresas_pendentes.extend(int(s["codi_emp"]) for s in sinais[idx:])
                break
            codi_emp = int(sinal["codi_emp"])
            q_kwargs = {"allow_business_hours": allow_bh, "timeout_override": timeout_ov}
            try:
                if int(sinal.get("qtd_saidas") or 0) > 0 or int(sinal.get("qtd_entradas") or 0) > 0:
                    self.safety_guard.throttle()
                    q04, _ = self._exec_reader_query(
                        "Q04_FISCAL_RESUMO_TRIBUTARIO",
                        (codi_emp, data_ini, data_fim, codi_emp, data_ini, data_fim),
                        **q_kwargs,
                    )
                    if q04:
                        self._enqueue_in_chunks("Q04_FISCAL_RESUMO_TRIBUTARIO", q04, competencia=comp_str)
                if int(sinal.get("qtd_saidas") or 0) > 0:
                    self.safety_guard.throttle()
                    q09, _ = self._exec_reader_query("Q09_FISCAL_DOCS_AUDITORIA", (codi_emp, data_ini, data_fim), **q_kwargs)
                    if q09:
                        self._enqueue_in_chunks(
                            "Q09_FISCAL_DOCS_AUDITORIA", q09, chunk_size=500, competencia=comp_str
                        )

                if int(sinal.get("qtd_saidas") or 0) > 0 or int(sinal.get("qtd_entradas") or 0) > 0:
                    self.safety_guard.throttle()
                    q13, _ = self._exec_reader_query(
                        "Q13_FISCAL_PRODUTOS_ST",
                        (codi_emp, data_ini, data_fim, codi_emp, data_ini, data_fim),
                        **q_kwargs,
                    )
                    if q13:
                        self._enqueue_in_chunks("Q13_FISCAL_PRODUTOS_ST", q13, chunk_size=500, competencia=comp_str)

                if int(sinal.get("qtd_saidas") or 0) > 0 or int(sinal.get("qtd_entradas") or 0) > 0 or int(sinal.get("qtd_servicos") or 0) > 0:
                    self.safety_guard.throttle()
                    q10, _ = self._exec_reader_query(
                        "Q10_FISCAL_CANCELADAS_DENEGADAS",
                        (codi_emp, data_ini, data_fim, codi_emp, data_ini, data_fim, codi_emp, data_ini, data_fim),
                        **q_kwargs,
                    )
                    if q10:
                        self._enqueue_in_chunks(
                            "Q10_FISCAL_CANCELADAS_DENEGADAS", q10, chunk_size=500, competencia=comp_str
                        )

                if int(sinal.get("qtd_servicos") or 0) > 0:
                    self.safety_guard.throttle()
                    q11, _ = self._exec_reader_query(
                        "Q11_FISCAL_SERVICOS_RETENCOES",
                        (data_ini, codi_emp, data_ini, data_fim),
                        **q_kwargs,
                    )
                    if q11:
                        self._enqueue_in_chunks("Q11_FISCAL_SERVICOS_RETENCOES", q11, competencia=comp_str)

                self.safety_guard.throttle()
                q05, _ = self._exec_reader_query("Q05_APURACOES_GUIAS", (codi_emp, data_ini), **q_kwargs)
                if q05:
                    self._enqueue_in_chunks("Q05_APURACOES_GUIAS", q05, competencia=comp_str)

                self.safety_guard.throttle()
                q12, _ = self._exec_reader_query("Q12_ICMS_SALDO_CREDOR_ANTERIOR", (codi_emp, data_ini), **q_kwargs)
                if q12:
                    self._enqueue_in_chunks("Q12_ICMS_SALDO_CREDOR_ANTERIOR", q12, competencia=comp_str)

                self.safety_guard.throttle()
                q18, _ = self._exec_reader_query(
                    "Q18_ICMS_AJUSTES_APURACAO",
                    (codi_emp, data_ini, data_fim) * 9,
                    **q_kwargs,
                )
                if q18:
                    self._enqueue_in_chunks("Q18_ICMS_AJUSTES_APURACAO", q18, competencia=comp_str)

                self.safety_guard.throttle()
                q06, _ = self._exec_reader_query("Q06_CONTABIL_SALDOS_MES", (codi_emp, data_ini, data_fim), **q_kwargs)
                if q06:
                    self._enqueue_in_chunks("Q06_CONTABIL_SALDOS_MES", q06, competencia=comp_str)

                if int(sinal.get("qtd_folha") or 0) > 0:
                    self.safety_guard.throttle()
                    q07_params = (
                        data_ini, data_fim,
                        data_ini, data_fim,
                        data_ini, data_fim,
                        data_ini, data_fim,
                        codi_emp, data_ini,
                    )
                    q07, _ = self._exec_reader_query("Q07_FOLHA_AGREGADA_MES", q07_params, **q_kwargs)
                    if q07:
                        self._enqueue_in_chunks("Q07_FOLHA_AGREGADA_MES", q07, competencia=comp_str)

                self._sync_simples_queries(codi_emp, comp_str, data_ini, q_kwargs)

                empresas_processadas += 1
            except Exception as exc:
                empresas_com_erro.append({"codi_emp": codi_emp, "erro": str(exc)})
                empresas_pendentes.append(codi_emp)

        return {
            "competencia": comp_str,
            "sinais": len(sinais),
            "empresas_processadas": empresas_processadas,
            "empresas_com_erro": empresas_com_erro,
            "empresas_pendentes": sorted(set(empresas_pendentes)),
            "interrompido_seguranca": interrompido,
        }

    def _sync_simples_queries(
        self,
        codi_emp: int,
        comp_str: str,
        data_ini: str,
        q_kwargs: Dict[str, Any],
    ) -> None:
        """Executa Q14-Q17 (Simples Nacional) para a empresa na competência."""
        mes_s, ano_s = comp_str.split("/", 1)
        ano, mes = int(ano_s), int(mes_s)
        # Janela de 12 meses anteriores à competência
        ano_ini, mes_ini = ano - 1, mes
        if mes == 1:
            ano_fim, mes_fim = ano - 1, 12
        else:
            ano_fim, mes_fim = ano, mes - 1
        ultimo_dia_fim = calendar.monthrange(ano_fim, mes_fim)[1]
        rbt_ini = f"{ano_ini:04d}-{mes_ini:02d}-01"
        rbt_fim = f"{ano_fim:04d}-{mes_fim:02d}-{ultimo_dia_fim:02d}"

        for query_id, params in (
            ("Q14_SIMPLES_APURACAO_MENSAL", (codi_emp, data_ini)),
            ("Q15_SIMPLES_RBT12_ANTERIOR", (codi_emp, rbt_ini, rbt_fim)),
            ("Q16_SIMPLES_FOLHA_ANTERIOR", (codi_emp, rbt_ini, rbt_fim)),
            ("Q17_SIMPLES_MONOFASICO", (codi_emp, data_ini)),
        ):
            self.safety_guard.throttle()
            rows, _ = self._exec_reader_query(query_id, params, **q_kwargs)
            if rows:
                self._enqueue_in_chunks(query_id, rows, competencia=comp_str)

    def _run_carga_entrada_st_6m(self, parametros: Dict[str, Any]) -> Dict[str, Any]:
        """Executa carga retroativa de entradas por produto (últimos 6 meses) via Q13B."""
        from calendar import monthrange
        from datetime import date as _date

        comp_str, _, _ = self._parse_competencia(parametros)
        mes_base, ano_base = (int(x) for x in comp_str.split("/"))
        single_codi = self._extract_single_codi_emp(parametros)
        meses_enviados = 0
        registros_enviados = 0

        for offset in range(6):
            m = mes_base - offset
            a = ano_base
            while m <= 0:
                m += 12
                a -= 1
            comp_m = f"{m:02d}/{a:04d}"
            d_ini = _date(a, m, 1).isoformat()
            d_fim = _date(a, m, monthrange(a, m)[1]).isoformat()
            if single_codi is not None:
                codis = [single_codi]
            else:
                sinais, _ = self.reader.execute_query(
                    "Q03_SINAIS_COMPETENCIA", (d_ini, d_fim, d_ini, d_fim, d_ini, d_fim, d_ini)
                )
                codis = [int(s["codi_emp"]) for s in sinais if int(s.get("qtd_entradas") or 0) > 0]
            for codi in codis:
                self.safety_guard.throttle()
                rows, _ = self._exec_reader_query(
                    "Q13B_FISCAL_ENTRADAS_PRODUTOS_ST",
                    (codi, d_ini, d_fim),
                    allow_business_hours=(single_codi is not None),
                )
                if rows:
                    self._enqueue_in_chunks("Q13_FISCAL_PRODUTOS_ST", rows, chunk_size=500, competencia=comp_m)
                    registros_enviados += len(rows)
            meses_enviados += 1
        return {"competencia_base": comp_str, "meses": meses_enviados, "registros": registros_enviados}

    def _enqueue_in_chunks(
        self,
        query_id: str,
        rows: List[Dict[str, Any]],
        chunk_size: int = 250,
        competencia: Optional[str] = None,
    ) -> None:
        for idx in range(0, len(rows), chunk_size):
            chunk = rows[idx : idx + chunk_size]
            self.spooler.enqueue_batch(query_id=query_id, records=chunk, competencia=competencia)

    def flush_spooler(self, limit: int = 100) -> int:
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
                resp = getattr(exc, "response", None)
                status_code = getattr(resp, "status_code", None)
                tentativas = int(lote.get("tentativas") or 0)
                if status_code in (400, 404, 413, 422) and tentativas >= 3:
                    self.spooler.mark_permanent_error(lote["batch_uuid"], str(exc))
                else:
                    self.spooler.mark_failed_attempt(lote["batch_uuid"], str(exc))
        return enviados
