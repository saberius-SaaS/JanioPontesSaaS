"""
Spooler offline, watermarks CDC e hashes de partição em SQLite com modo WAL.
"""
import json
import os
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional


class LocalSpooler:
    """Persistência local resiliente (SQLite WAL) para garantir entrega idempotente."""

    def __init__(self, db_path: str):
        parent = os.path.dirname(os.path.abspath(db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS watermarks (
                    chave TEXT PRIMARY KEY,
                    valor TEXT NOT NULL,
                    atualizado_em TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS particao_hashes (
                    particao_key TEXT PRIMARY KEY,
                    particao_hash TEXT NOT NULL,
                    atualizado_em TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS spool_lotes (
                    batch_uuid TEXT PRIMARY KEY,
                    query_id TEXT NOT NULL,
                    competencia TEXT,
                    particao_hash TEXT,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'PENDENTE',
                    tentativas INTEGER NOT NULL DEFAULT 0,
                    ultimo_erro TEXT,
                    criado_em TEXT NOT NULL
                );
                """
            )

    def get_watermark(self, chave: str, default: str = "0") -> str:
        with self._connect() as conn:
            row = conn.execute("SELECT valor FROM watermarks WHERE chave = ?", (chave,)).fetchone()
            return row["valor"] if row else default

    def set_watermark(self, chave: str, valor: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO watermarks (chave, valor, atualizado_em) VALUES (?, ?, ?)
                ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor, atualizado_em = excluded.atualizado_em
                """,
                (chave, str(valor), now),
            )

    def get_particao_hash(self, particao_key: str) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT particao_hash FROM particao_hashes WHERE particao_key = ?",
                (particao_key,),
            ).fetchone()
            return row["particao_hash"] if row else None

    def set_particao_hash(self, particao_key: str, particao_hash: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO particao_hashes (particao_key, particao_hash, atualizado_em) VALUES (?, ?, ?)
                ON CONFLICT(particao_key) DO UPDATE SET
                    particao_hash = excluded.particao_hash,
                    atualizado_em = excluded.atualizado_em
                """,
                (particao_key, particao_hash, now),
            )

    def enqueue_batch(
        self,
        *,
        query_id: str,
        records: List[Dict[str, Any]],
        competencia: Optional[str] = None,
        particao_hash: Optional[str] = None,
        batch_uuid: Optional[str] = None,
    ) -> str:
        bid = batch_uuid or str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO spool_lotes
                (batch_uuid, query_id, competencia, particao_hash, payload_json, status, criado_em)
                VALUES (?, ?, ?, ?, ?, 'PENDENTE', ?)
                """,
                (bid, query_id, competencia, particao_hash, json.dumps(records, default=str), now),
            )
        return bid

    def list_pending_batches(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM spool_lotes WHERE status = 'PENDENTE' ORDER BY tentativas ASC, criado_em ASC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def count_pending(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS total FROM spool_lotes WHERE status = 'PENDENTE'").fetchone()
            return int(row["total"]) if row else 0

    def mark_sent(self, batch_uuid: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE spool_lotes SET status = 'ENVIADO' WHERE batch_uuid = ?", (batch_uuid,))

    def mark_failed_attempt(self, batch_uuid: str, erro: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE spool_lotes SET tentativas = tentativas + 1, ultimo_erro = ? WHERE batch_uuid = ?",
                (erro[:1000], batch_uuid),
            )

    def mark_permanent_error(self, batch_uuid: str, erro: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE spool_lotes SET status = 'ERRO_PERMANENTE', tentativas = tentativas + 1, ultimo_erro = ? WHERE batch_uuid = ?",
                (erro[:1000], batch_uuid),
            )

    def purge_sent_batches(self, retention_days: int = 7) -> int:
        """Remove lotes ENVIADO mais antigos que retention_days sem afetar PENDENTE/watermarks."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM spool_lotes WHERE status = 'ENVIADO' AND criado_em < ?",
                (cutoff,),
            )
            deleted = int(cur.rowcount or 0)
        return deleted
