"""
Pacote Modular de Ingestão e Processamento de Relatórios Fiscais e Contábeis.
Reexporta a interface unificada ReportIngestionService e utilitários de parsing.
"""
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
from .engine import ReportIngestionService, processar_relatorio

__all__ = [
    "ReportIngestionService",
    "parse_float_br",
    "processar_relatorio",
    "consolidar_relatorios",
    "extrair_texto_arquivo",
    "identificar_tipo_relatorio",
    "extrair_periodo",
    "extrair_dados_balancete",
    "extrair_dados_dre",
    "extrair_dados_folha",
    "extrair_dados_dominio_saidas",
    "extrair_dados_dominio_entradas",
    "extrair_dados_dominio_servicos",
    "extrair_dados_faturamento_a10",
    "extrair_dados_jettax_entradas",
    "extrair_dados_jettax_apuracao",
    "extrair_dados_pgdas"
]
