"""
Testes Unitários do PlanejamentoTributarioService e Submodalidades do Lucro Real.
Valida isoladamente:
1. Simples Nacional, Lucro Presumido, Lucro Real Macro e Fator R.
2. Análise de Submodalidades (Trimestral vs Anual Estimativa com Trava dos 30%).
3. Fluxo progressivo em 2 etapas (solicitação sob demanda de balancetes trimestrais).
Zero requisições HTTP, 100% síncrono e tempo de execução < 500ms.
"""
import pytest
from app.services.planejamento_tributario_service import (
    PlanejamentoTributarioService,
    DadosPlanejamentoInput,
    BalanceteTrimestralInput,
    CenarioTributarioResult,
    RelatorioComparativoResult,
    LucroRealSubmodalidadesEngine,
)


def test_calcular_fator_r():
    """Valida o cálculo percentual do Fator R (Folha / Receita)."""
    fator = PlanejamentoTributarioService.calcular_fator_r(300_000.0, 1_000_000.0)
    assert fator == 0.30
    assert PlanejamentoTributarioService.calcular_fator_r(50_000.0, 0.0) == 0.0


def test_simples_nacional_comercio_anexo_i():
    """Valida Simples Nacional para Comércio (Anexo I)."""
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=300_000.0,
        despesas_pessoal_anual=60_000.0,
        tipo_atividade="COMERCIO"
    )
    resultado = PlanejamentoTributarioService.calcular_simples_nacional(dados)
    assert resultado.elegivel is True
    assert resultado.detalhes["anexo_enquadrado"] == "ANEXO_I"
    assert round(resultado.aliquota_efetiva, 4) == 0.0532
    assert resultado.total_tributos == 15960.0


def test_simples_nacional_fator_r_enquadramento():
    """Valida Fator R enquadrando no Anexo III (>=28%) ou Anexo V (<28%)."""
    dados_iii = DadosPlanejamentoInput(
        receita_bruta_anual=500_000.0,
        despesas_pessoal_anual=150_000.0,  # 30%
        tipo_atividade="SERVICOS_INTELECTUAIS"
    )
    res_iii = PlanejamentoTributarioService.calcular_simples_nacional(dados_iii)
    assert res_iii.detalhes["anexo_enquadrado"] == "ANEXO_III"

    dados_v = DadosPlanejamentoInput(
        receita_bruta_anual=500_000.0,
        despesas_pessoal_anual=100_000.0,  # 20%
        tipo_atividade="SERVICOS_INTELECTUAIS"
    )
    res_v = PlanejamentoTributarioService.calcular_simples_nacional(dados_v)
    assert res_v.detalhes["anexo_enquadrado"] == "ANEXO_V"
    assert res_v.total_tributos > res_iii.total_tributos


def test_simples_nacional_anexo_iv_com_cpp():
    """Valida Anexo IV onde a CPP incide fora do DAS."""
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=400_000.0,
        despesas_pessoal_anual=100_000.0,
        tipo_atividade="SERVICOS_ANEXO_IV",
        aliquota_cpp_patronal=0.288
    )
    res = PlanejamentoTributarioService.calcular_simples_nacional(dados)
    assert res.detalhes["anexo_enquadrado"] == "ANEXO_IV"
    assert res.inss_patronal_folha == 28_800.0


def test_simples_nacional_acima_do_teto():
    """Valida inelegibilidade ao Simples quando faturamento > R$ 4,8M."""
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=5_200_000.0,
        despesas_pessoal_anual=1_000_000.0
    )
    res = PlanejamentoTributarioService.calcular_simples_nacional(dados)
    assert res.elegivel is False
    assert "excede o teto legal" in res.motivo_inelegibilidade


def test_lucro_presumido_servicos():
    """Valida apuração do Lucro Presumido para serviços (32% presunção)."""
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=1_000_000.0,
        despesas_pessoal_anual=200_000.0,
        tipo_atividade="SERVICOS_GERAIS",
        aliquota_iss=0.05,
        aliquota_cpp_patronal=0.288
    )
    res = PlanejamentoTributarioService.calcular_lucro_presumido(dados)
    assert res.elegivel is True
    assert res.tributos_sobre_faturamento == 86_500.0
    assert res.irpj == 56_000.0
    assert res.csll == 28_800.0
    assert res.inss_patronal_folha == 57_600.0
    assert res.total_tributos == 228_900.0


def test_lucro_real_servicos():
    """Valida apuração do Lucro Real Macro com aproveitamento de créditos."""
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=1_000_000.0,
        despesas_pessoal_anual=200_000.0,
        cmv_csp_anual=100_000.0,
        despesas_operacionais_anual=200_000.0,
        lucro_liquido_contabil=500_000.0,
        tipo_atividade="SERVICOS_GERAIS",
        aliquota_iss=0.05,
        aliquota_cpp_patronal=0.288
    )
    res = PlanejamentoTributarioService.calcular_lucro_real(dados)
    assert res.elegivel is True
    assert res.irpj == 101_000.0
    assert res.csll == 45_000.0
    assert res.inss_patronal_folha == 57_600.0


def test_submodalidade_lucro_real_com_prejuizo_trava_30():
    """Valida que prejuízo no 2º tri favorece a Estimativa Anual com suspensão em vez do Trimestral."""
    trimestres = [
        BalanceteTrimestralInput(trimestre=1, receita_bruta=500_000.0, lucro_liquido_contabil=100_000.0),
        BalanceteTrimestralInput(trimestre=2, receita_bruta=400_000.0, lucro_liquido_contabil=-80_000.0),  # Prejuízo!
        BalanceteTrimestralInput(trimestre=3, receita_bruta=500_000.0, lucro_liquido_contabil=50_000.0),   # Lucro pequeno
        BalanceteTrimestralInput(trimestre=4, receita_bruta=600_000.0, lucro_liquido_contabil=120_000.0)
    ]
    sub_res = LucroRealSubmodalidadesEngine.analisar(
        trimestres=trimestres,
        tipo_atividade="SERVICOS_GERAIS"
    )
    assert sub_res.houve_prejuizo_trimestral is True
    assert "ESTIMATIVA" in sub_res.modalidade_recomendada
    # Na apuração anual o imposto deve ser menor ou igual, sem travar na compensação
    assert sub_res.total_anual_estimativa <= sub_res.total_trimestral
    assert len(sub_res.trimestres_detalhes) == 4


def test_submodalidade_lucro_real_estavel_trimestral():
    """Valida recomendação do Trimestral quando os 4 trimestres são lucrativos e regulares."""
    trimestres = [
        BalanceteTrimestralInput(trimestre=1, receita_bruta=500_000.0, lucro_liquido_contabil=50_000.0),
        BalanceteTrimestralInput(trimestre=2, receita_bruta=500_000.0, lucro_liquido_contabil=50_000.0),
        BalanceteTrimestralInput(trimestre=3, receita_bruta=500_000.0, lucro_liquido_contabil=50_000.0),
        BalanceteTrimestralInput(trimestre=4, receita_bruta=500_000.0, lucro_liquido_contabil=50_000.0)
    ]
    sub_res = LucroRealSubmodalidadesEngine.analisar(
        trimestres=trimestres,
        tipo_atividade="SERVICOS_GERAIS"
    )
    assert sub_res.houve_prejuizo_trimestral is False
    assert sub_res.modalidade_recomendada == "LUCRO REAL TRIMESTRAL"


def test_fluxo_progressivo_solicita_trimestrais_quando_real_vence():
    """Valida que quando o Lucro Real vence sem balancetes trimestrais, o sistema orienta a postagem sob demanda."""
    # Empresa com faturamento acima de 4.8M (fora do Simples) e margem de lucro baixa (5%), onde o Real vence o Presumido
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=6_000_000.0,
        despesas_pessoal_anual=1_000_000.0,
        cmv_csp_anual=3_500_000.0,
        despesas_operacionais_anual=1_200_000.0,
        lucro_liquido_contabil=300_000.0,  # Lucro baixo: 5% da receita
        tipo_atividade="COMERCIO",
        regime_atual="LUCRO PRESUMIDO"
    )
    relatorio = PlanejamentoTributarioService.gerar_relatorio_comparativo(dados)
    assert relatorio.regime_recomendado == "LUCRO REAL"
    assert relatorio.solicitar_balancetes_trimestrais is True
    assert "poste os balancetes trimestrais" in relatorio.orientacao_balancetes_trimestrais
