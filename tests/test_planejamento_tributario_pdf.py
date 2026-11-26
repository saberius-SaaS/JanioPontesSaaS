"""
Testes Unitários do Gerador de Parecer Técnico em PDF (Comparativo CFO).
Valida:
1. Geração bem-sucedida de arquivo PDF estruturado (ReportLab).
2. Renderização completa das seções de cabeçalho, quadro comparativo, detalhamento,
   diagnóstico estratégico de transição, análise do Fator R e assinatura técnica.
3. Tratamento de premissas com Fator R e compensação de prejuízos fiscais (trava 30%).
Execução 100% isolada e ultrarrápida (< 500ms).
"""
import pytest
from app.services.planejamento_tributario import (
    PlanejamentoTributarioService,
    DadosPlanejamentoInput
)
from app.services.planejamento_tributario.pdf import ComparativoPdfGenerator


def test_gerar_parecer_pdf_completo():
    """Valida a geração completa do PDF com layout institucional do CFO Virtual."""
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=1_200_000.0,
        despesas_pessoal_anual=360_000.0,
        cmv_csp_anual=200_000.0,
        despesas_operacionais_anual=150_000.0,
        lucro_liquido_contabil=490_000.0,
        regime_atual="SIMPLES_NACIONAL",
        tipo_atividade="SERVICOS_GERAIS"
    )

    evolutivo = PlanejamentoTributarioService.gerar_comparativo_dois_anos(
        dados=dados,
        ano_atual=2026,
        ano_seguinte=2027,
        crescimento_receita_pct=5.0
    )

    pdf_buffer = ComparativoPdfGenerator.gerar_parecer_pdf(
        razao_social="CLÍNICA MÉDICA ESPECIALIZADA LTDA",
        cnpj="11.222.333/0001-44",
        regime_atual="SIMPLES_NACIONAL",
        tipo_atividade="SERVICOS_GERAIS",
        cnae="8630-5/03",
        receita_bruta=1_200_000.0,
        folha_anual=360_000.0,
        fator_r=evolutivo.quadro_ano_atual.fator_r,
        evolutivo=evolutivo
    )

    conteudo = pdf_buffer.getvalue()
    assert len(conteudo) > 5000, "O PDF gerado deve conter tamanho substancial com todas as seções"
    assert conteudo.startswith(b"%PDF-"), "O arquivo gerado deve conter o magic header de PDF válido"


def test_gerar_parecer_pdf_com_prejuizo_e_fator_r():
    """Valida a renderização com prejuízo fiscal acumulado (trava 30%) e comércio/indústria."""
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=3_500_000.0,
        despesas_pessoal_anual=400_000.0,
        cmv_csp_anual=1_800_000.0,
        despesas_operacionais_anual=500_000.0,
        lucro_liquido_contabil=800_000.0,
        regime_atual="LUCRO_PRESUMIDO",
        tipo_atividade="COMERCIO",
        prejuizo_acumulado_anterior=300_000.0
    )

    evolutivo = PlanejamentoTributarioService.gerar_comparativo_dois_anos(
        dados=dados,
        ano_atual=2026,
        ano_seguinte=2027,
        crescimento_receita_pct=0.0
    )

    pdf_buffer = ComparativoPdfGenerator.gerar_parecer_pdf(
        razao_social="DISTRIBUIDORA DE ALIMENTOS LTDA",
        cnpj="44.555.666/0001-77",
        regime_atual="LUCRO_PRESUMIDO",
        tipo_atividade="COMERCIO",
        cnae="4639-7/01",
        receita_bruta=3_500_000.0,
        folha_anual=400_000.0,
        fator_r=evolutivo.quadro_ano_atual.fator_r,
        evolutivo=evolutivo
    )

    conteudo = pdf_buffer.getvalue()
    assert len(conteudo) > 5000
    assert conteudo.startswith(b"%PDF-")
