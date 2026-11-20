"""
Motor Central de Ingestão e Processamento de Relatórios Fiscais e Contábeis.
Orquestra a identificação, delegação de parsers especializados e interface unificada ReportIngestionService.
"""
import re
from typing import Any, Dict, List, Optional, Tuple

from ._common import (
    parse_float_br,
    extrair_texto_arquivo,
    extrair_texto_pdf,
    extrair_texto_xlsx,
    extrair_texto_csv,
    identificar_tipo_relatorio,
    extrair_periodo
)
from .balancete_parser import extrair_dados_balancete
from .dre_parser import extrair_dados_dre
from .folha_parser import extrair_total_bloco_folha, extrair_dados_folha
from .operacoes_parser import (
    extrair_dados_dominio_saidas,
    extrair_dados_dominio_entradas,
    extrair_dados_dominio_servicos
)
from .apuracao_fiscal_parser import (
    extrair_dados_faturamento_a10,
    extrair_dados_jettax_entradas,
    extrair_dados_jettax_apuracao,
    extrair_dados_pgdas
)
from .consolidator import consolidar_relatorios


def processar_relatorio(
    content: bytes,
    filename: str,
    tipo_forcado: Optional[str] = None,
    sistema_sugerido: Optional[str] = None,
    regime: Optional[str] = None
) -> Dict[str, Any]:
    """
    Processa um único relatório: extrai texto, identifica tipo, competência
    e os valores tributários/financeiros específicos.
    """
    texto = extrair_texto_arquivo(content, filename)
    if not texto:
        return {
            "sucesso": False,
            "erro": "Não foi possível extrair texto do documento ou arquivo está vazio.",
            "filename": filename
        }

    tipo_rel, sistema = identificar_tipo_relatorio(texto, filename)

    if tipo_forcado:
        tipo_rel = tipo_forcado
        if sistema == "INDEFINIDO":
            if tipo_rel.startswith("DOMINIO") or tipo_rel in ("PGDAS_EXTRATO", "FATURAMENTO_DESTINATARIOS"):
                sistema = "DOMINIO"
            elif tipo_rel.startswith("JETTAX"):
                sistema = "JETTAX"
            elif tipo_rel.startswith("A10"):
                sistema = "A10"
    elif sistema_sugerido:
        if sistema == "INDEFINIDO":
            sistema = sistema_sugerido
        if tipo_rel == "OUTROS_DOCUMENTOS":
            fn_up = filename.upper()
            fn_clean = re.sub(r"[\s._\-]+", "", fn_up)
            if sistema_sugerido == "DOMINIO":
                if "SAIDA" in fn_clean:
                    tipo_rel = "DOMINIO_SAIDAS"
                elif "ENTRADA" in fn_clean or "COMPRA" in fn_clean:
                    tipo_rel = "DOMINIO_ENTRADAS"
                elif "SERVIC" in fn_clean and "FOLHA" not in fn_clean:
                    tipo_rel = "DOMINIO_SERVICOS"
                elif "FOLHA" in fn_clean:
                    tipo_rel = "DOMINIO_FOLHA"
                elif "DRE" in fn_clean:
                    tipo_rel = "DOMINIO_DRE"
                elif "BALANCETE" in fn_clean or "BALANCO" in fn_clean:
                    tipo_rel = "DOMINIO_BALANCETE"
                elif "PGDAS" in fn_clean or "SIMPLES" in fn_clean:
                    tipo_rel = "PGDAS_EXTRATO"
            elif sistema_sugerido == "JETTAX":
                if "ENTRADA" in fn_clean or "COMPRA" in fn_clean or "CFOP" in fn_clean:
                    tipo_rel = "JETTAX_ENTRADAS"
                elif "APURA" in fn_clean or "TRIBUTO" in fn_clean:
                    tipo_rel = "JETTAX_APURACAO"
            elif sistema_sugerido == "A10":
                tipo_rel = "A10_FATURAMENTO"

    periodo = extrair_periodo(texto)
    valores_extraidos: Dict[str, float] = {}

    if tipo_rel == "DOMINIO_SAIDAS":
        valores_extraidos = extrair_dados_dominio_saidas(texto)
    elif tipo_rel == "DOMINIO_ENTRADAS":
        valores_extraidos = extrair_dados_dominio_entradas(texto)
    elif tipo_rel == "DOMINIO_FOLHA":
        valores_extraidos = extrair_dados_folha(texto)
    elif tipo_rel in ("DOMINIO_SERVICOS", "FATURAMENTO_DESTINATARIOS"):
        valores_extraidos = extrair_dados_dominio_servicos(texto)
        if not valores_extraidos or (valores_extraidos.get("percentual_b2b", 0) == 0 and valores_extraidos.get("faturamento_anual_total", 0) == 0):
            alt = extrair_dados_faturamento_a10(texto)
            if alt:
                valores_extraidos.update(alt)
    elif tipo_rel == "DOMINIO_DRE":
        valores_extraidos = extrair_dados_dre(texto)
    elif tipo_rel == "DOMINIO_BALANCETE":
        valores_extraidos = extrair_dados_balancete(texto, regime=regime)
    elif tipo_rel == "A10_FATURAMENTO":
        valores_extraidos = extrair_dados_faturamento_a10(texto)
    elif tipo_rel == "JETTAX_ENTRADAS":
        valores_extraidos = extrair_dados_jettax_entradas(texto)
        if not valores_extraidos or not valores_extraidos.get("compras_insumos_com_credito"):
            alt_ent = extrair_dados_dominio_entradas(texto)
            if alt_ent:
                valores_extraidos.update(alt_ent)
    elif tipo_rel == "JETTAX_APURACAO":
        valores_extraidos = extrair_dados_jettax_apuracao(texto)
    elif tipo_rel == "PGDAS_EXTRATO":
        valores_extraidos = extrair_dados_pgdas(texto)

    return {
        "sucesso": True,
        "tipo_relatorio": tipo_rel,
        "sistema_origem": sistema,
        "nome_arquivo": filename,
        "periodo_detectado": periodo,
        "dados_extraidos": valores_extraidos,
        "tamanho_bytes": len(content)
    }


class ReportIngestionService:
    """Motor de extração multi-formato para Domínio, Jettax e A10."""

    @classmethod
    def extrair_texto_arquivo(cls, content: bytes, filename: str) -> str:
        return extrair_texto_arquivo(content, filename)

    @classmethod
    def _extrair_texto_pdf(cls, content: bytes) -> str:
        return extrair_texto_pdf(content)

    @classmethod
    def _extrair_texto_xlsx(cls, content: bytes) -> str:
        return extrair_texto_xlsx(content)

    @classmethod
    def _extrair_texto_csv(cls, content: bytes) -> str:
        return extrair_texto_csv(content)

    @classmethod
    def identificar_tipo_relatorio(cls, texto: str, filename: str) -> Tuple[str, str]:
        return identificar_tipo_relatorio(texto, filename)

    @classmethod
    def extrair_periodo(cls, texto: str) -> Optional[str]:
        return extrair_periodo(texto)

    @classmethod
    def processar_relatorio(
        cls,
        content: bytes,
        filename: str,
        tipo_forcado: Optional[str] = None,
        sistema_sugerido: Optional[str] = None,
        regime: Optional[str] = None
    ) -> Dict[str, Any]:
        return processar_relatorio(
            content=content,
            filename=filename,
            tipo_forcado=tipo_forcado,
            sistema_sugerido=sistema_sugerido,
            regime=regime
        )

    @classmethod
    def consolidar_relatorios(
        cls,
        resultados_individuais: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        return consolidar_relatorios(resultados_individuais)

    @classmethod
    def _extrair_total_bloco_folha(cls, bloco: str) -> float:
        return extrair_total_bloco_folha(bloco)

    @classmethod
    def _extrair_dados_folha(cls, texto: str) -> Dict[str, float]:
        return extrair_dados_folha(texto)

    @classmethod
    def _extrair_dados_dre(cls, texto: str) -> Dict[str, float]:
        return extrair_dados_dre(texto)

    @classmethod
    def _extrair_dados_balancete(cls, texto: str, regime: Optional[str] = None) -> Dict[str, float]:
        return extrair_dados_balancete(texto, regime=regime)

    @classmethod
    def _extrair_dados_faturamento_a10(cls, texto: str) -> Dict[str, float]:
        return extrair_dados_faturamento_a10(texto)

    @classmethod
    def _extrair_dados_dominio_saidas(cls, texto: str) -> Dict[str, float]:
        return extrair_dados_dominio_saidas(texto)

    @classmethod
    def _extrair_dados_dominio_entradas(cls, texto: str) -> Dict[str, float]:
        return extrair_dados_dominio_entradas(texto)

    @classmethod
    def _extrair_dados_jettax_entradas(cls, texto: str) -> Dict[str, float]:
        return extrair_dados_jettax_entradas(texto)

    @classmethod
    def _extrair_dados_jettax_apuracao(cls, texto: str) -> Dict[str, float]:
        return extrair_dados_jettax_apuracao(texto)

    @classmethod
    def _extrair_dados_pgdas(cls, texto: str) -> Dict[str, float]:
        return extrair_dados_pgdas(texto)

    @classmethod
    def _extrair_dados_dominio_servicos(cls, texto: str) -> Dict[str, float]:
        return extrair_dados_dominio_servicos(texto)
