"""
Serviço de Consulta Cadastral de CNPJ e CNAEs (BrasilAPI / Dados Públicos da Receita Federal).
Permite enquadramento setorial automático para a Reforma Tributária (EC 132/2023).
"""
import datetime
import re
import logging
from typing import Dict, Any, Optional
import httpx

from app.services.reforma_tributaria.sector_rules_engine import SectorRulesEngine

logger = logging.getLogger(__name__)

BRASIL_API_CNPJ_URL = "https://brasilapi.com.br/api/cnpj/v1/{cnpj}"


class CNPJService:
    """Serviço assíncrono para obtenção de CNAEs e dados cadastrais de CNPJ."""

    @staticmethod
    def sanitizar_cnpj(cnpj: Optional[str]) -> Optional[str]:
        """Remove pontuações e retorna apenas os 14 dígitos numéricos do CNPJ."""
        if not cnpj:
            return None
        limpo = re.sub(r"\D", "", str(cnpj).strip())
        return limpo if len(limpo) == 14 else None

    @staticmethod
    def formatar_cnae(cnae_val: Optional[Any]) -> str:
        """
        Formata um código CNAE numérico ou texto no padrão oficial: 0000-0/00.
        Exemplo: 6920601 -> 6920-6/01 ou '6920601' -> '6920-6/01'.
        """
        if not cnae_val:
            return ""
        digitos = re.sub(r"\D", "", str(cnae_val).strip())
        if len(digitos) == 7:
            return f"{digitos[:4]}-{digitos[4]}/{digitos[5:]}"
        return str(cnae_val).strip()

    @classmethod
    async def consultar_cnpj(cls, cnpj: Optional[str]) -> Optional[Dict[str, Any]]:
        """
        Consulta a BrasilAPI para obter CNAE principal, secundários e dados cadastrais.
        Retorna dicionário estruturado com enquadramento setorial automático ou None se falhar.
        """
        cnpj_limpo = cls.sanitizar_cnpj(cnpj)
        if not cnpj_limpo:
            logger.warning(f"CNPJ inválido ou incompleto fornecido para consulta: {cnpj}")
            return None

        url = BRASIL_API_CNPJ_URL.format(cnpj=cnpj_limpo)

        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(url, headers={"Accept": "application/json"})
                if resp.status_code == 404:
                    logger.info(f"CNPJ {cnpj_limpo} não localizado na base pública.")
                    return None
                if resp.status_code != 200:
                    logger.warning(f"Erro na consulta BrasilAPI para CNPJ {cnpj_limpo}: status {resp.status_code}")
                    return None

                data = resp.json()
        except Exception as e:
            logger.warning(f"Falha de comunicação ao consultar BrasilAPI para CNPJ {cnpj_limpo}: {e}")
            return None

        # Extração e normalização dos dados
        cnae_fiscal_raw = str(data.get("cnae_fiscal") or "").strip()
        cnae_fiscal_fmt = cls.formatar_cnae(cnae_fiscal_raw)
        cnae_fiscal_desc = data.get("cnae_fiscal_descricao") or ""

        # Enquadramento setorial do CNAE principal
        setor_principal = SectorRulesEngine.identificar_setor_por_cnae(cnae_fiscal_fmt or cnae_fiscal_raw)
        regras_principal = dict(SectorRulesEngine.obter_regras_setor(setor_principal))
        regras_principal["percentual_reducao"] = regras_principal.get("reducao_aliquota", 0.0)

        # Mapeamento de CNAEs secundários com seus respectivos enquadramentos
        cnaes_secundarios_raw = data.get("cnaes_secundarios") or []
        cnaes_secundarios = []
        for item in cnaes_secundarios_raw:
            cod_raw = str(item.get("codigo") or "").strip()
            cod_fmt = cls.formatar_cnae(cod_raw)
            desc = item.get("descricao") or ""
            setor_sec = SectorRulesEngine.identificar_setor_por_cnae(cod_fmt or cod_raw)
            cnaes_secundarios.append({
                "codigo": cod_fmt,
                "codigo_limpo": cod_raw,
                "descricao": desc,
                "setor": setor_sec
            })

        return {
            "sucesso": True,
            "cnpj": cnpj_limpo,
            "razao_social": data.get("razao_social") or "",
            "nome_fantasia": data.get("nome_fantasia") or "",
            "situacao_cadastral": data.get("descricao_situacao_cadastral") or "",
            "data_inicio_atividade": data.get("data_inicio_atividade") or None,
            "opcao_pelo_simples": data.get("opcao_pelo_simples"),
            "data_opcao_pelo_simples": data.get("data_opcao_pelo_simples") or None,
            "opcao_pelo_mei": data.get("opcao_pelo_mei"),
            "data_opcao_pelo_mei": data.get("data_opcao_pelo_mei") or None,
            "cnae_principal": cnae_fiscal_fmt,
            "cnae_principal_limpo": cnae_fiscal_raw,
            "cnae_principal_descricao": cnae_fiscal_desc,
            "setor_sugerido": setor_principal,
            "regras_setor": regras_principal,
            "cnaes_secundarios": cnaes_secundarios
        }

    @classmethod
    async def obter_data_abertura(cls, cnpj: Optional[str]) -> Optional[datetime.date]:
        """
        Consulta o CNPJ e retorna a data oficial de início de atividade / abertura na Receita Federal
        como objeto datetime.date, ou None se indisponível.
        """
        info = await cls.consultar_cnpj(cnpj)
        if not info:
            return None
        dt_raw = info.get("data_inicio_atividade")
        if not dt_raw:
            return None
        try:
            return datetime.date.fromisoformat(str(dt_raw).strip()[:10])
        except Exception:
            return None

