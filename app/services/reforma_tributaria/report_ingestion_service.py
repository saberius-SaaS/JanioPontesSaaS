"""
Fachada (Facade) para o Serviço de Ingestão e Extração Inteligente de Relatórios Fiscais e Contábeis.
Mantém 100% de compatibilidade retroativa com todos os módulos e testes existentes no SaaS.
"""
from app.services.reforma_tributaria.ingestion import (
    ReportIngestionService,
    parse_float_br,
    processar_relatorio,
    consolidar_relatorios,
    extrair_texto_arquivo,
    identificar_tipo_relatorio,
    extrair_periodo,
    extrair_dados_balancete,
    extrair_dados_dre,
    extrair_dados_folha,
    extrair_dados_dominio_saidas,
    extrair_dados_dominio_entradas,
    extrair_dados_dominio_servicos,
    extrair_dados_faturamento_a10,
    extrair_dados_jettax_entradas,
    extrair_dados_jettax_apuracao,
    extrair_dados_pgdas
)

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
