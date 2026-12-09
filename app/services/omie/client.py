"""Cliente HTTP assíncrono para a API JSON-RPC da Omie."""
from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional
import httpx

from app.core.config import settings


class OmieAPIError(Exception):
    """Erro retornado pela API da Omie ou falha de comunicação."""

    def __init__(self, message: str, status_code: Optional[int] = None, detail: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail


class OmieClient:
    """Encapsula chamadas JSON-RPC à API v1 da Omie."""

    BASE_URL = "https://app.omie.com.br/api/v1"

    def __init__(
        self,
        app_key: Optional[str] = None,
        app_secret: Optional[str] = None,
        timeout: float = 20.0,
    ):
        self.app_key = (app_key or settings.OMIE_APP_KEY).strip()
        self.app_secret = (app_secret or settings.OMIE_APP_SECRET).strip()
        self.timeout = timeout

    def _ensure_credentials(self) -> None:
        if not self.app_key or not self.app_secret:
            raise OmieAPIError("Credenciais OMIE_APP_KEY / OMIE_APP_SECRET não configuradas.")

    async def call(self, endpoint: str, method: str, param: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Executa uma chamada JSON-RPC na API da Omie."""
        self._ensure_credentials()
        url = f"{self.BASE_URL}/{endpoint.lstrip('/')}"
        payload = {
            "call": method,
            "app_key": self.app_key,
            "app_secret": self.app_secret,
            "param": [param or {}],
        }
        data: Dict[str, Any] = {}
        for tentativa in range(4):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(url, json=payload)
            except httpx.HTTPError as exc:
                if tentativa < 3:
                    await asyncio.sleep(1.5 * (tentativa + 1))
                    continue
                raise OmieAPIError(f"Falha de comunicação com a Omie: {exc}") from exc

            if response.status_code == 429 and tentativa < 3:
                await asyncio.sleep(2.0 * (tentativa + 1))
                continue

            try:
                data = response.json()
            except ValueError as exc:
                raise OmieAPIError(
                    f"Resposta inválida da Omie (HTTP {response.status_code})",
                    status_code=response.status_code,
                ) from exc

            fault_msg = str(data.get("faultstring") or "")
            if "já existe uma requisição desse método sendo executada" in fault_msg.lower() and tentativa < 3:
                await asyncio.sleep(2.5 * (tentativa + 1))
                continue
            break

        if response.status_code >= 400 or "faultstring" in data:
            fault = data.get("faultstring") or f"Erro HTTP {response.status_code}"
            raise OmieAPIError(fault, status_code=response.status_code, detail=data)

        return data

    async def listar_clientes(self, pagina: int = 1, registros_por_pagina: int = 50) -> Dict[str, Any]:
        return await self.call(
            "geral/clientes/",
            "ListarClientes",
            {"pagina": pagina, "registros_por_pagina": registros_por_pagina, "apenas_importado_api": "N"},
        )

    async def listar_contratos(self, pagina: int = 1, registros_por_pagina: int = 50) -> Dict[str, Any]:
        return await self.call(
            "servicos/contrato/",
            "ListarContratos",
            {"pagina": pagina, "registros_por_pagina": registros_por_pagina, "apenas_importado_api": "N"},
        )

    async def listar_contas_receber(self, pagina: int = 1, registros_por_pagina: int = 50) -> Dict[str, Any]:
        return await self.call(
            "financas/contareceber/",
            "ListarContasReceber",
            {"pagina": pagina, "registros_por_pagina": registros_por_pagina, "apenas_importado_api": "N"},
        )

    async def listar_nfse(self, pagina: int = 1, registros_por_pagina: int = 50) -> Dict[str, Any]:
        return await self.call(
            "servicos/nfse/",
            "ListarNFSEs",
            {"nPagina": pagina, "nRegPorPagina": registros_por_pagina},
        )

    async def listar_movimentos(
        self,
        pagina: int = 1,
        registros_por_pagina: int = 50,
        data_inicio: Optional[str] = None,
        data_fim: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"nPagina": pagina, "nRegPorPagina": registros_por_pagina}
        if data_inicio:
            payload["dDtPagtoDe"] = data_inicio
        if data_fim:
            payload["dDtPagtoAte"] = data_fim
        return await self.call("financas/mf/", "ListarMovimentos", payload)

    async def listar_contas_correntes(self, pagina: int = 1, registros_por_pagina: int = 50) -> Dict[str, Any]:
        """Lista contas correntes cadastradas na Omie (geral/contacorrente)."""
        return await self.call(
            "geral/contacorrente/",
            "ListarContasCorrentes",
            {"pagina": pagina, "registros_por_pagina": registros_por_pagina, "apenas_importado_api": "N"},
        )

    async def listar_categorias(self, pagina: int = 1, registros_por_pagina: int = 100) -> Dict[str, Any]:
        """Lista categorias financeiras da Omie para mapeamento De-Para."""
        return await self.call(
            "geral/categorias/",
            "ListarCategorias",
            {"pagina": pagina, "registros_por_pagina": registros_por_pagina},
        )

    async def consultar_contrato(self, n_cod_ctr: int) -> Dict[str, Any]:
        return await self.call("servicos/contrato/", "ConsultarContrato", {"nCodCtr": int(n_cod_ctr)})

    async def incluir_contrato(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return await self.call("servicos/contrato/", "IncluirContrato", payload)

    async def alterar_contrato(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return await self.call("servicos/contrato/", "AlterarContrato", payload)

    async def faturar_lote_contrato(self, codigo_lote: str, n_cod_ctr: Optional[int] = None) -> Dict[str, Any]:
        param: Dict[str, Any] = {"cCodIntLote": codigo_lote}
        if n_cod_ctr is not None:
            param["nCodCtr"] = int(n_cod_ctr)
        return await self.call("servicos/contratolote/", "FaturarLoteContrato", param)

    async def status_lote_contrato(self, codigo_lote: str) -> Dict[str, Any]:
        return await self.call("servicos/contratolote/", "StatusLoteContrato", {"cCodIntLote": codigo_lote})

    async def incluir_conta_receber(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return await self.call("financas/contareceber/", "IncluirContaReceber", payload)

    async def gerar_boleto(self, n_cod_titulo: int) -> Dict[str, Any]:
        return await self.call("financas/contareceberboleto/", "GerarBoleto", {"nCodTitulo": int(n_cod_titulo)})

    async def obter_boleto(self, n_cod_titulo: int) -> Dict[str, Any]:
        return await self.call("financas/contareceberboleto/", "ObterBoleto", {"nCodTitulo": int(n_cod_titulo)})
