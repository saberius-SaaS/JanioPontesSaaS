"""
Leitor Read-Only para Sybase SQL Anywhere 17 via ODBC 64-bit ({SQL Anywhere 17}).
Força ISOLATION LEVEL = 0 (READ UNCOMMITTED) e executa apenas query_ids da allowlist.
"""
import time
from typing import Any, Dict, List, Optional, Tuple

from agent_dominio.queries_catalog import get_query_spec
from agent_dominio.safety_guard import SybaseSafetyGuard

try:
    import pyodbc
except ImportError:
    pyodbc = None


_FORBIDDEN_SQL_TOKENS = ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "ALTER ", "TRUNCATE ", "GRANT ", "REVOKE ")


class SybaseReader:
    """Executor seguro e read-only de consultas catalogadas no Sybase."""

    def __init__(
        self,
        *,
        host: str = "192.168.0.3",
        port: int = 2638,
        server_name: str = "dmcontabil",
        db_name: str = "contabil",
        uid: str = "INTEGRA_SAAS",
        pwd: str = "",
        driver: str = "{SQL Anywhere 17}",
        connection_factory=None,
        safety_guard: Optional[SybaseSafetyGuard] = None,
    ):
        self.host = host
        self.port = port
        self.server_name = server_name
        self.db_name = db_name
        self.uid = uid
        self.pwd = pwd
        self.driver = driver
        self._connection_factory = connection_factory
        self.safety_guard = safety_guard

    def build_connection_string(self) -> str:
        return (
            f"Driver={self.driver};"
            f"Host={self.host}:{self.port};"
            f"ServerName={self.server_name};"
            f"DatabaseName={self.db_name};"
            f"UID={self.uid};"
            f"PWD={self.pwd};"
            "ReadOnly=YES;"
            "AutoStop=NO;"
        )

    def _connect(self):
        if self._connection_factory is not None:
            return self._connection_factory()
        if pyodbc is None:
            raise RuntimeError("pyodbc não instalado neste ambiente.")
        return pyodbc.connect(self.build_connection_string(), autocommit=True, timeout=10)

    def check_health(self) -> Tuple[str, int, Optional[str]]:
        """Executa probe leve read-only e retorna (status, latencia_ms, versao_sybase)."""
        conn = self._connect()
        try:
            t0 = time.perf_counter()
            cur = conn.cursor()
            cur.execute("SET TEMPORARY OPTION ISOLATION_LEVEL = 0")
            cur.execute("SELECT @@VERSION")
            row = cur.fetchone()
            lat_ms = int((time.perf_counter() - t0) * 1000)
            version_str = str(row[0])[:60] if row else None
            return "OK", lat_ms, version_str
        finally:
            conn.close()

    def check_active_connections(self) -> Optional[int]:
        """Consulta quantidade de conexões ativas no Sybase (read-only), retornando None se indisponível."""
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute("SET TEMPORARY OPTION ISOLATION_LEVEL = 0")
            for sql in (
                "SELECT COUNT(*) FROM bethadba.geconexoesativas",
                "SELECT COUNT(*) FROM sa_conn_info()",
            ):
                try:
                    cur.execute(sql)
                    row = cur.fetchone()
                    if row is not None and row[0] is not None:
                        return int(row[0])
                except Exception:
                    continue
            return None
        finally:
            conn.close()

    def execute_query(
        self,
        query_id: str,
        params: Tuple[Any, ...] = (),
        *,
        allow_business_hours: bool = False,
        timeout_override: Optional[int] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Executa um query_id autorizado da allowlist com ISOLATION_LEVEL = 0."""
        spec = get_query_spec(query_id)
        sql_upper = spec.sql.lstrip().upper()
        if not sql_upper.startswith("SELECT ") or any(tok in sql_upper for tok in _FORBIDDEN_SQL_TOKENS):
            raise ValueError(f"Consulta bloqueada por política read-only: {query_id}")
        if self.safety_guard is not None and spec.is_heavy:
            if self.safety_guard.is_circuit_open():
                raise RuntimeError("Circuit breaker aberto: Sybase sob latência elevada ou indisponível.")
            if not allow_business_hours and not self.safety_guard.is_heavy_window_open():
                raise RuntimeError("Consulta pesada bloqueada no horário comercial (07:30-18:30 Seg-Sex).")
        t0 = time.perf_counter()
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute("SET TEMPORARY OPTION ISOLATION_LEVEL = 0")
            effective_timeout = timeout_override if timeout_override is not None else spec.timeout_seconds
            if hasattr(conn, "timeout"):
                try:
                    conn.timeout = effective_timeout
                except Exception:
                    pass
            cur.execute(spec.sql, params)
            columns = [desc[0].lower() for desc in cur.description] if cur.description else []
            rows = [dict(zip(columns, row)) for row in cur.fetchall()]
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            return rows, elapsed_ms
        finally:
            conn.close()
