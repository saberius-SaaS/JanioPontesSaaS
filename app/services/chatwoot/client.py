"""
Cliente Base HTTP e Cache em Memória do Chatwoot
Central de Atendimento - Janio Pontes Contabilidade
"""
import httpx
import asyncio
import logging
import re
import time
from typing import Optional, Dict, Any

from app.core.config import settings

logger = logging.getLogger(__name__)


class ChatwootClientBase:
    """
    Gerencia conexão HTTP, headers de autenticação, pool assíncrono httpx e caches locais.
    """
    # Cache em memória para contornar restrições de permissão na Conta 1 e aceleração de roteamento departamental
    _recent_conversations_cache: Dict[int, Dict[str, Any]] = {}
    _last_account_1_conversation: Optional[Dict[str, Any]] = None
    _phone_active_dept_cache: Dict[str, Dict[str, Any]] = {}

    def __init__(self):
        self.base_url = settings.CHATWOOT_BASE_URL.rstrip('/')
        self.api_token = settings.CHATWOOT_API_TOKEN
        self.account_id = settings.CHATWOOT_ACCOUNT_ID

        self.headers = {
            "api-access-token": self.api_token,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        self._client: Optional[httpx.AsyncClient] = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            timeout_config = httpx.Timeout(connect=3.0, read=10.0, write=5.0, pool=10.0)
            limits = httpx.Limits(max_keepalive_connections=20, max_connections=50, keepalive_expiry=30.0)
            self._client = httpx.AsyncClient(timeout=timeout_config, limits=limits)
        return self._client

    async def _request(
        self,
        method: str,
        endpoint: str,
        data: Optional[Dict[str, Any]] = None,
        account_id: Optional[int] = None
    ) -> Optional[Dict[str, Any]]:
        if not self.api_token:
            logger.warning("Chatwoot API Token não configurado. Ignorando chamada.")
            return None

        acc_id = account_id or self.account_id
        url = f"{self.base_url}/api/v1/accounts/{acc_id}/{endpoint}"
        client = self._get_client()

        for attempt in range(1, 3):
            try:
                response = await client.request(method, url, headers=self.headers, json=data)
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as e:
                status_code = e.response.status_code
                if status_code in (502, 503, 504, 429) and attempt < 2:
                    await asyncio.sleep(0.3)
                    continue
                logger.error(f"Erro HTTP na API do Chatwoot ({url}): {status_code} - {e.response.text}")
                return None
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError, httpx.NetworkError) as e:
                if attempt < 2:
                    await asyncio.sleep(0.3)
                    continue
                logger.error(f"Erro na API do Chatwoot ({url}): {str(e)}")
                return None
            except Exception as e:
                logger.error(f"Erro na API do Chatwoot ({url}): {str(e)}")
                return None
        return None

    def registrar_conversa_cache(self, conv_id: int, data: dict) -> None:
        if conv_id and data:
            self._recent_conversations_cache[conv_id] = data

    def obter_conversa_cache(self, conv_id: int) -> Optional[dict]:
        return self._recent_conversations_cache.get(conv_id)

    def registrar_ultima_conta_1(self, data: dict) -> None:
        if data:
            self._last_account_1_conversation = data

    def obter_ultima_conta_1(self) -> Optional[dict]:
        return self._last_account_1_conversation

    def registrar_ativo_departamento(self, phone: Optional[str], account_id: int, conversation_id: int) -> None:
        """Registra a conversa de departamento ativa para um telefone no cache."""
        if not phone or not account_id or not conversation_id:
            return
        digits = re.sub(r'[^0-9]', '', str(phone))
        if digits:
            entry = {
                "account_id": account_id,
                "conversation_id": conversation_id,
                "timestamp": time.time()
            }
            self._phone_active_dept_cache[digits] = entry
            if digits.startswith("55") and len(digits) >= 12:
                self._phone_active_dept_cache[digits[2:]] = entry
            if len(digits) in (10, 11):
                self._phone_active_dept_cache[f"55{digits}"] = entry

    def obter_ativo_departamento(self, phone: Optional[str]) -> Optional[Dict[str, Any]]:
        """Retorna os dados da conversa de departamento ativa em cache (TTL 24h)."""
        if not phone:
            return None
        digits = re.sub(r'[^0-9]', '', str(phone))
        if not digits:
            return None
        entry = self._phone_active_dept_cache.get(digits)
        if not entry and digits.startswith("55") and len(digits) >= 12:
            entry = self._phone_active_dept_cache.get(digits[2:])
        if not entry and len(digits) in (10, 11):
            entry = self._phone_active_dept_cache.get(f"55{digits}")

        if entry:
            # Validade do cache: 24 horas (86400s)
            if time.time() - entry.get("timestamp", 0) < 86400:
                return entry
            else:
                self.limpar_ativo_departamento(phone)
        return None

    def limpar_ativo_departamento(self, phone: Optional[str]) -> None:
        """Limpa o registro de departamento ativo quando a conversa é encerrada/resolvida."""
        if not phone:
            return
        digits = re.sub(r'[^0-9]', '', str(phone))
        if digits:
            self._phone_active_dept_cache.pop(digits, None)
            if digits.startswith("55") and len(digits) >= 12:
                self._phone_active_dept_cache.pop(digits[2:], None)
            if len(digits) in (10, 11):
                self._phone_active_dept_cache.pop(f"55{digits}", None)
