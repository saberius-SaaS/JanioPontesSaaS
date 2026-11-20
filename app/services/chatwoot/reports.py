"""
Relatórios, Agentes e Platform SSO no Chatwoot
Central de Atendimento - Janio Pontes Contabilidade
"""
import httpx
import logging
from typing import Optional, Dict, Any

from app.core.config import settings

logger = logging.getLogger(__name__)


class ChatwootReportsMixin:
    """
    Mixin para relatórios métricos de SLA/conversas, listagem de agentes da conta e SSO via Platform API.
    """

    async def get_account_report_summary(
        self,
        account_id: int,
        since: int,
        until: int
    ) -> Optional[Dict[str, Any]]:
        """Busca resumo métrico oficial da conta no Chatwoot (conversas, mensagens, SLA/FRT e resoluções)."""
        endpoint = f"reports/summary?type=account&since={since}&until={until}"
        return await self._request("GET", endpoint, account_id=account_id)

    async def get_agent_report_summary(
        self,
        account_id: int,
        agent_id: int,
        since: int,
        until: int
    ) -> Optional[Dict[str, Any]]:
        """Busca resumo métrico oficial de um agente específico no Chatwoot."""
        endpoint = f"reports/summary?type=agent&id={agent_id}&since={since}&until={until}"
        return await self._request("GET", endpoint, account_id=account_id)

    async def get_account_agents(self, account_id: int) -> list:
        """Busca lista de atendentes/agentes vinculados à conta no Chatwoot."""
        resp = await self._request("GET", "agents", account_id=account_id)
        if isinstance(resp, list):
            return resp
        if isinstance(resp, dict):
            if "payload" in resp and isinstance(resp["payload"], list):
                return resp["payload"]
            if "data" in resp and isinstance(resp["data"], list):
                return resp["data"]
        return []

    async def get_sso_url(self, user_id: int) -> Optional[str]:
        """
        Gera um URL mágico de login para um usuário usando a Platform API.
        Requer CHATWOOT_PLATFORM_TOKEN.
        """
        if not settings.CHATWOOT_PLATFORM_TOKEN:
            logger.error("CHATWOOT_PLATFORM_TOKEN não configurado. Impossível gerar SSO.")
            return None

        url = f"{self.base_url}/platform/api/v1/users/{user_id}/login"
        headers = {
            "api-access-token": settings.CHATWOOT_PLATFORM_TOKEN,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

        async with httpx.AsyncClient() as client:
            try:
                response = await client.request("GET", url, headers=headers, timeout=10.0)
                response.raise_for_status()
                data = response.json()
                return data.get("url")
            except Exception as e:
                logger.error(f"Erro na Platform API do Chatwoot ({url}): {str(e)}")
                return None
