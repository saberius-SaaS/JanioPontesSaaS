"""
Testes de integridade da refatoração modular do serviço de ingestão de relatórios.
Valida o Padrão Facade, a reexportação de parsers e o processamento/consolidação.
Execução síncrona, zero network calls e tempo < 0.50s.
"""
import pytest
from app.services.reforma_tributaria import report_ingestion_service
from app.services.reforma_tributaria.report_ingestion_service import (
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
from app.services.reforma_tributaria.ingestion import (
    ReportIngestionService as PkgReportIngestionService,
    parse_float_br as pkg_parse_float_br
)


def test_ingestion_facade_reexports():
    """Valida se o Facade reexporta todas as classes, métodos e funções utilitárias."""
    assert report_ingestion_service.ReportIngestionService is not None
    assert report_ingestion_service.ReportIngestionService is PkgReportIngestionService
    assert report_ingestion_service.parse_float_br is pkg_parse_float_br

    metodos = [
        ReportIngestionService.extrair_texto_arquivo,
        ReportIngestionService._extrair_texto_pdf,
        ReportIngestionService._extrair_texto_xlsx,
        ReportIngestionService._extrair_texto_csv,
        ReportIngestionService.identificar_tipo_relatorio,
        ReportIngestionService.extrair_periodo,
        ReportIngestionService.processar_relatorio,
        ReportIngestionService.consolidar_relatorios,
        ReportIngestionService._extrair_total_bloco_folha,
        ReportIngestionService._extrair_dados_folha,
        ReportIngestionService._extrair_dados_dre,
        ReportIngestionService._extrair_dados_balancete,
        ReportIngestionService._extrair_dados_faturamento_a10,
        ReportIngestionService._extrair_dados_dominio_saidas,
        ReportIngestionService._extrair_dados_dominio_entradas,
        ReportIngestionService._extrair_dados_jettax_entradas,
        ReportIngestionService._extrair_dados_jettax_apuracao,
        ReportIngestionService._extrair_dados_pgdas,
        ReportIngestionService._extrair_dados_dominio_servicos,
    ]
    for m in metodos:
        assert callable(m), f"Método {m} deve ser chamável"


def test_parse_float_br():
    """Valida conversão de formato de moeda brasileira."""
    assert parse_float_br("1.250.340,50") == 1250340.50
    assert parse_float_br("R$ 10.000,00") == 10000.00
    assert parse_float_br("(500,25)") == -500.25
    assert parse_float_br("-1.200,00") == -1200.00
    assert parse_float_br(1500) == 1500.0
    assert parse_float_br(None) == 0.0
    assert parse_float_br("") == 0.0


def test_identificacao_e_extracao_periodo():
    """Valida identificação heurística de tipo e período."""
    texto_dre = "DEMONSTRAÇÃO DO RESULTADO DO EXERCÍCIO - DRE\nRECEITA BRUTA: 500.000,00\nPeríodo: 01/2025 a 12/2025"
    tipo, sist = ReportIngestionService.identificar_tipo_relatorio(texto_dre, "dre_2025.txt")
    assert tipo == "DOMINIO_DRE"
    assert sist == "DOMINIO"

    periodo = ReportIngestionService.extrair_periodo(texto_dre)
    assert periodo is not None
    assert "2025" in periodo


def test_processamento_e_consolidacao_relatorios():
    """Valida processamento de relatório e regras de precedência da consolidação."""
    conteudo_csv = b"CFOP;ENTRADA;VALOR CONTABIL;COMPRA\n5102;MERCADORIA;150000,00;SIM\nTotal Geral das Entradas: R$ 150.000,00"
    resultado = ReportIngestionService.processar_relatorio(conteudo_csv, "jettax_entradas.csv")
    assert resultado["sucesso"] is True
    assert resultado["tipo_relatorio"] == "JETTAX_ENTRADAS"
    assert resultado["dados_extraidos"].get("compras_insumos_com_credito") == 150000.00

    # Consolidação com precedência de folha
    rel_balancete = {
        "sucesso": True,
        "tipo_relatorio": "DOMINIO_BALANCETE",
        "periodo_detectado": "01/2025 a 12/2025",
        "dados_extraidos": {
            "faturamento_anual_total": 2000000.00,
            "despesas_folha_salarios": 400000.00
        }
    }
    rel_folha = {
        "sucesso": True,
        "tipo_relatorio": "DOMINIO_FOLHA",
        "periodo_detectado": "01/2025 a 12/2025",
        "dados_extraidos": {
            "despesas_folha_salarios": 480000.00
        }
    }
    consolidado = ReportIngestionService.consolidar_relatorios([rel_balancete, rel_folha])
    assert consolidado["dados_consolidados"]["faturamento_anual_total"] == 2000000.00
    # Regra soberana: Resumo Oficial de Folha deve prevalecer sobre subconta do balancete
    assert consolidado["dados_consolidados"]["despesas_folha_salarios"] == 480000.00
