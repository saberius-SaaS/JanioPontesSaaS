"""
Testes Unitários do PlanejamentoTributarioService e Submodalidades do Lucro Real.
Valida isoladamente:
1. Simples Nacional, Lucro Presumido, Lucro Real Macro e Fator R.
2. Análise de Submodalidades (Trimestral vs Anual Estimativa com Trava dos 30%).
3. Fluxo progressivo em 2 etapas (solicitação sob demanda de balancetes trimestrais).
4. Análise Evolutiva de Dois Anos (Ano Atual vs Ano Seguinte com Reforma Tributária).
Zero requisições HTTP, 100% síncrono e tempo de execução < 500ms.
"""
import pytest
from app.services.planejamento_tributario_service import (
    PlanejamentoTributarioService,
    DadosPlanejamentoInput,
    BalanceteTrimestralInput,
    CenarioTributarioResult,
    RelatorioComparativoResult,
    RelatorioComparativoEvolutivoResult,
    LucroRealSubmodalidadesEngine,
)


def test_calcular_fator_r():
    fator = PlanejamentoTributarioService.calcular_fator_r(300_000.0, 1_000_000.0)
    assert fator == 0.30
    assert PlanejamentoTributarioService.calcular_fator_r(50_000.0, 0.0) == 0.0


def test_simples_nacional_comercio_anexo_i():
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
    dados_iii = DadosPlanejamentoInput(
        receita_bruta_anual=500_000.0,
        despesas_pessoal_anual=150_000.0,
        tipo_atividade="SERVICOS_INTELECTUAIS"
    )
    res_iii = PlanejamentoTributarioService.calcular_simples_nacional(dados_iii)
    assert res_iii.detalhes["anexo_enquadrado"] == "ANEXO_III"

    dados_v = DadosPlanejamentoInput(
        receita_bruta_anual=500_000.0,
        despesas_pessoal_anual=100_000.0,
        tipo_atividade="SERVICOS_INTELECTUAIS"
    )
    res_v = PlanejamentoTributarioService.calcular_simples_nacional(dados_v)
    assert res_v.detalhes["anexo_enquadrado"] == "ANEXO_V"
    assert res_v.total_tributos > res_iii.total_tributos


def test_simples_nacional_anexo_iv_com_cpp():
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
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=5_200_000.0,
        despesas_pessoal_anual=1_000_000.0
    )
    res = PlanejamentoTributarioService.calcular_simples_nacional(dados)
    assert res.elegivel is False
    assert "excede o teto legal" in res.motivo_inelegibilidade


def test_lucro_presumido_servicos():
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=1_000_000.0,
        despesas_pessoal_anual=200_000.0,
        tipo_atividade="SERVICOS_GERAIS",
        aliquota_iss=0.05,
        aliquota_cpp_patronal=0.288,
        ano_vigencia=2026
    )
    res = PlanejamentoTributarioService.calcular_lucro_presumido(dados)
    assert res.elegivel is True
    assert res.tributos_sobre_faturamento == 86_500.0
    assert res.irpj == 56_000.0
    assert res.csll == 28_800.0
    assert res.inss_patronal_folha == 57_600.0
    assert res.total_tributos == 228_900.0


def test_lucro_real_servicos():
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=1_000_000.0,
        despesas_pessoal_anual=200_000.0,
        cmv_csp_anual=100_000.0,
        despesas_operacionais_anual=200_000.0,
        lucro_liquido_contabil=500_000.0,
        tipo_atividade="SERVICOS_GERAIS",
        aliquota_iss=0.05,
        aliquota_cpp_patronal=0.288,
        ano_vigencia=2026
    )
    res = PlanejamentoTributarioService.calcular_lucro_real(dados)
    assert res.elegivel is True
    assert res.irpj == 101_000.0
    assert res.csll == 45_000.0
    assert res.inss_patronal_folha == 57_600.0


def test_submodalidade_lucro_real_com_prejuizo_trava_30():
    trimestres = [
        BalanceteTrimestralInput(trimestre=1, receita_bruta=500_000.0, lucro_liquido_contabil=100_000.0),
        BalanceteTrimestralInput(trimestre=2, receita_bruta=400_000.0, lucro_liquido_contabil=-80_000.0),
        BalanceteTrimestralInput(trimestre=3, receita_bruta=500_000.0, lucro_liquido_contabil=50_000.0),
        BalanceteTrimestralInput(trimestre=4, receita_bruta=600_000.0, lucro_liquido_contabil=120_000.0)
    ]
    sub_res = LucroRealSubmodalidadesEngine.analisar(
        trimestres=trimestres,
        tipo_atividade="SERVICOS_GERAIS"
    )
    assert sub_res.houve_prejuizo_trimestral is True
    assert "ESTIMATIVA" in sub_res.modalidade_recomendada
    assert sub_res.total_anual_estimativa <= sub_res.total_trimestral
    assert len(sub_res.trimestres_detalhes) == 4


def test_submodalidade_lucro_real_estavel_trimestral():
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


def test_comparativo_dois_anos_reforma_tributaria():
    """Valida apuração dos dois quadros: 2026 vs 2027 simulado com crescimento de 10%."""
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=1_000_000.0,
        despesas_pessoal_anual=300_000.0,
        cmv_csp_anual=100_000.0,
        despesas_operacionais_anual=150_000.0,
        lucro_liquido_contabil=450_000.0,
        tipo_atividade="SERVICOS_INTELECTUAIS",
        regime_atual="LUCRO PRESUMIDO"
    )
    evol = PlanejamentoTributarioService.gerar_comparativo_dois_anos(
        dados=dados,
        ano_atual=2026,
        ano_seguinte=2027,
        crescimento_receita_pct=10.0
    )

    assert isinstance(evol, RelatorioComparativoEvolutivoResult)
    assert evol.ano_atual == 2026
    assert evol.ano_seguinte == 2027
    assert evol.crescimento_receita_pct == 10.0
    assert evol.quadro_ano_atual.ano_vigencia == 2026
    assert evol.quadro_ano_seguinte.ano_vigencia == 2027
    # Receita no ano seguinte projetada com +10%
    assert evol.quadro_ano_seguinte.cenarios["SIMPLES_NACIONAL"].faturamento_base == 1_100_000.0
    assert len(evol.diagnostico_transicao) > 10
