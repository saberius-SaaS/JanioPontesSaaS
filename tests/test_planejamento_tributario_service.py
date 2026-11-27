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


def test_lucro_real_com_compensacao_prejuizo_anterior_trava_30():
    """Valida aplicação estrita da trava legal dos 30% (Lei 8.981/95) sobre prejuízos fiscais anteriores."""
    # Lucro apurado: R$ 1.000.000,00
    # Prejuízo fiscal acumulado: R$ 500.000,00
    # Limite 30%: R$ 300.000,00
    # Compensado: R$ 300.000,00
    # Base tributável final: R$ 700.000,00
    # Saldo remanescente de prejuízo: R$ 200.000,00
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=2_000_000.0,
        despesas_pessoal_anual=200_000.0,
        cmv_csp_anual=300_000.0,
        despesas_operacionais_anual=500_000.0,
        lucro_liquido_contabil=1_000_000.0,
        prejuizo_acumulado_anterior=500_000.0,
        tipo_atividade="SERVICOS_GERAIS"
    )
    res = PlanejamentoTributarioService.calcular_lucro_real(dados)
    assert res.elegivel is True
    assert res.detalhes["lucro_apurado_antes_compensacao"] == 1_000_000.0
    assert res.detalhes["prejuizo_acumulado_inicial"] == 500_000.0
    assert res.detalhes["limite_trava_30_pct"] == 300_000.0
    assert res.detalhes["prejuizo_compensado"] == 300_000.0
    assert res.detalhes["lucro_tributavel_apurado"] == 700_000.0
    assert res.detalhes["saldo_prejuizo_remanescente"] == 200_000.0
    # IRPJ sobre 700.000: 15% * 700k (105k) + 10% * (700k - 240k) (46k) = 151k
    assert res.irpj == 151_000.0
    # CSLL sobre 700.000: 9% * 700k = 63k
    assert res.csll == 63_000.0
    # Economia de 34% sobre os 300k compensados: 102.000,00
    assert res.detalhes["economia_compensacao_prejuizo"] == 102_000.0


def test_extrair_dados_balancete_contas_operacionais_e_prejuizos():
    """Valida extração da Conta 4 (Despesa/Custos), despesas operacionais, prejuízos no PL e lucro."""
    from app.services.reforma_tributaria.ingestion.balancete_parser import extrair_dados_balancete

    texto_balancete = """
    290 4 6.830.088,60D0,00 9.200.000,00 2.369.911,40DESPESA / CUSTOS
    295 4.2 5.601.886,25D0,00 7.808.967,34 2.207.081,09DESPESAS OPERACIONAIS
    (-) PREJUÍZOS ACUMULADOS 267 2.3.40.100.02 6.720.869,45D6.715.804,06D
    RESULTADO DO EXERCÍCIO 473 5.1.40.100.01 0,000,00 2.518.638,79 2.518.638,79RESULTADO DO EXERCÍCIO
    RECEITA BRUTA 10.621.856,33C
    """
    valores = extrair_dados_balancete(texto_balancete)
    assert valores["faturamento_anual_total"] == 10_621_856.33
    assert valores["total_despesas_balancete"] == 6_830_088.60
    assert valores["despesas_operacionais"] == 5_601_886.25
    assert valores["prejuizo_acumulado_anterior"] == 6_720_869.45
    assert valores["lucro_liquido_contabil"] == 2_518_638.79


def test_gerar_comparativo_dois_anos_transporte_prejuizo_fiscal_remanescente():
    """Valida transporte automático do saldo de prejuízo fiscal remanescente para o ano projetado."""
    dados = DadosPlanejamentoInput(
        receita_bruta_anual=10_000_000.0,
        despesas_pessoal_anual=100_000.0,
        cmv_csp_anual=4_000_000.0,
        despesas_operacionais_anual=1_000_000.0,
        lucro_liquido_contabil=1_500_000.0,
        prejuizo_acumulado_anterior=5_000_000.0,
        tipo_atividade="SERVICOS_INTELECTUAIS",
        regime_atual="LUCRO REAL"
    )
    evol = PlanejamentoTributarioService.gerar_comparativo_dois_anos(
        dados=dados,
        ano_atual=2026,
        ano_seguinte=2027,
        crescimento_receita_pct=0.0
    )
    # Ano atual: lucro apurado 1.5M, compensou 30% (450k), saldo remanescente = 4.550.000,00
    detalhes_2026 = evol.quadro_ano_atual.cenarios["LUCRO_REAL"].detalhes
    assert detalhes_2026["prejuizo_compensado"] == 450_000.0
    assert detalhes_2026["saldo_prejuizo_remanescente"] == 4_550_000.0

    # Ano seguinte: deve ter herdado os 4.550.000,00 e compensado mais 450.000,00
    detalhes_2027 = evol.quadro_ano_seguinte.cenarios["LUCRO_REAL"].detalhes
    assert detalhes_2027["prejuizo_acumulado_inicial"] == 4_550_000.0
    assert detalhes_2027["prejuizo_compensado"] == 450_000.0
    assert detalhes_2027["saldo_prejuizo_remanescente"] == 4_100_000.0

    # Não deve haver virada indevida de regime para Presumido
    assert evol.houve_virada_regime is False
    assert evol.regime_atual_vencedor == "LUCRO REAL"
    assert evol.regime_seguinte_vencedor == "LUCRO REAL"
    assert "✅ Manutenção Estratégica Confirmada" in evol.diagnostico_transicao
