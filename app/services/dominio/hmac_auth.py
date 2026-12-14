"""
Autenticação Zero Trust HMAC-SHA256 + Anti-Replay (Timestamp + Nonce) para o Agente Domínio.
"""
import hashlib
import hmac
import os
import threading
import time
from typing import Dict, Optional

MAX_CLOCK_SKEW_SECONDS = 300
_NONCE_CACHE_MAX_SIZE = 10000


class NonceReplayStore:
    """Armazenamento thread-safe com TTL de nonces recentes para proteção anti-replay."""

    def __init__(self, ttl_seconds: int = MAX_CLOCK_SKEW_SECONDS):
        self._ttl = ttl_seconds
        self._seen: Dict[str, float] = {}
        self._lock = threading.Lock()

    def register_or_reject(self, nonce_key: str, now_ts: Optional[float] = None) -> bool:
        """Retorna True se o nonce é inédito; False se for replay dentro da janela."""
        now = now_ts if now_ts is not None else time.time()
        with self._lock:
            expired = [k for k, exp in self._seen.items() if exp <= now]
            for k in expired:
                del self._seen[k]
            if nonce_key in self._seen:
                return False
            if len(self._seen) >= _NONCE_CACHE_MAX_SIZE:
                oldest = min(self._seen, key=self._seen.get)
                del self._seen[oldest]
            self._seen[nonce_key] = now + self._ttl
            return True

    def clear(self) -> None:
        with self._lock:
            self._seen.clear()


_default_nonce_store = NonceReplayStore()


def get_dominio_hmac_secret() -> str:
    """Obtém a chave HMAC configurada via Secret Manager/env."""
    return os.getenv("DOMINIO_AGENT_HMAC_SECRET", "").strip()


def compute_canonical_signature(
    secret: str,
    method: str,
    path: str,
    timestamp: str,
    nonce: str,
    body_bytes: bytes,
) -> str:
    """Gera assinatura hex HMAC-SHA256 conforme contrato do protocolo v1."""
    body_sha256 = hashlib.sha256(body_bytes or b"").hexdigest()
    canonical = f"{method.upper()}\n{path}\n{timestamp}\n{nonce}\n{body_sha256}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


def verify_agent_hmac_request(
    *,
    secret: str,
    method: str,
    path: str,
    timestamp_str: str,
    nonce: str,
    signature_hex: str,
    body_bytes: bytes,
    agent_id: str = "",
    now_ts: Optional[float] = None,
    nonce_store: Optional[NonceReplayStore] = None,
) -> tuple[bool, str]:
    """Valida janela de timestamp, assinatura HMAC em tempo constante e unicidade do nonce."""
    if not secret:
        return False, "Segredo HMAC não configurado no servidor."
    if not timestamp_str or not nonce or not signature_hex:
        return False, "Cabeçalhos de autenticação HMAC incompletos."

    try:
        req_ts = int(timestamp_str)
    except ValueError:
        return False, "Timestamp inválido."

    now = now_ts if now_ts is not None else time.time()
    if abs(now - req_ts) > MAX_CLOCK_SKEW_SECONDS:
        return False, "Timestamp fora da janela de tolerância (300s)."

    expected = compute_canonical_signature(secret, method, path, timestamp_str, nonce, body_bytes)
    if not hmac.compare_digest(expected.lower(), signature_hex.strip().lower()):
        return False, "Assinatura HMAC inválida."

    store = nonce_store or _default_nonce_store
    nonce_key = f"{agent_id}:{nonce}"
    if not store.register_or_reject(nonce_key, now_ts=now):
        return False, "Nonce já utilizado (replay detectado)."

    return True, "OK"
