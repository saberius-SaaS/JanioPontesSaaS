"""
Cliente HTTPS Outbound-Only (Gzip + HMAC-SHA256 + Anti-Replay) para o Cloud Run.
"""
import gzip
import hashlib
import hmac
import json
import time
import uuid
from typing import Any, Dict, List, Optional

import httpx


class DominioCloudClient:
    """Comunica-se exclusivamente via HTTPS de saída com assinatura HMAC-SHA256."""

    def __init__(
        self,
        *,
        base_url: str,
        agent_id: str,
        hmac_secret: str,
        timeout_seconds: float = 30.0,
        http_client: Optional[httpx.Client] = None,
    ):
        self.base_url = base_url.rstrip("/")
        if not self.base_url.startswith("https://"):
            raise ValueError("base_url do DominioCloudClient deve usar HTTPS (https://).")
        self.agent_id = agent_id.strip()
        self.hmac_secret = hmac_secret.strip()
        self._client = http_client or httpx.Client(timeout=timeout_seconds, verify=True)

    def _build_signed_headers(self, method: str, path: str, body_bytes: bytes, compressed: bool) -> Dict[str, str]:
        ts = str(int(time.time()))
        nonce = str(uuid.uuid4())
        body_sha256 = hashlib.sha256(body_bytes).hexdigest()
        canonical = f"{method.upper()}\n{path}\n{ts}\n{nonce}\n{body_sha256}".encode("utf-8")
        signature = hmac.new(self.hmac_secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()

        headers = {
            "Content-Type": "application/json",
            "X-Dominio-Agent-Id": self.agent_id,
            "X-Dominio-Timestamp": ts,
            "X-Dominio-Nonce": nonce,
            "X-Dominio-Signature": signature,
        }
        if compressed:
            headers["Content-Encoding"] = "gzip"
        return headers

    def _post(self, path: str, payload: Dict[str, Any], compress: bool = True) -> Dict[str, Any]:
        raw = json.dumps(payload, default=str).encode("utf-8")
        body = gzip.compress(raw) if compress else raw
        headers = self._build_signed_headers("POST", path, body, compressed=compress)
        resp = self._client.post(f"{self.base_url}{path}", content=body, headers=headers)
        resp.raise_for_status()
        return resp.json()

    def send_heartbeat(
        self,
        *,
        hostname: str,
        versao_agente: str,
        versao_sybase: Optional[str],
        status_sybase: str,
        latencia_ms: Optional[int],
        ultimo_seq_audados: int,
        fila_spooler: int,
    ) -> Dict[str, Any]:
        return self._post(
            "/api/v1/dominio/heartbeat",
            {
                "hostname": hostname,
                "versao_agente": versao_agente,
                "versao_sybase": versao_sybase,
                "status_sybase": status_sybase,
                "latencia_ms": latencia_ms,
                "ultimo_seq_audados": ultimo_seq_audados,
                "fila_spooler": fila_spooler,
            },
            compress=False,
        )

    def push_batch(
        self,
        *,
        batch_uuid: str,
        query_id: str,
        records: List[Dict[str, Any]],
        competencia: Optional[str] = None,
        particao_hash: Optional[str] = None,
        tempo_ms: Optional[int] = None,
    ) -> Dict[str, Any]:
        return self._post(
            "/api/v1/dominio/ingest",
            {
                "batch_uuid": batch_uuid,
                "query_id": query_id,
                "competencia": competencia,
                "particao_hash": particao_hash,
                "tempo_ms": tempo_ms,
                "records": records,
            },
            compress=True,
        )

    def ack_command(
        self,
        comando_id: str,
        *,
        status: str,
        resultado: Optional[Dict[str, Any]] = None,
        erro_mensagem: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self._post(
            f"/api/v1/dominio/commands/{comando_id}/ack",
            {
                "status": status,
                "resultado": resultado,
                "erro_mensagem": erro_mensagem,
            },
            compress=False,
        )
