"""
Testes unitários do motor tributário da Reforma Tributária (Fase 2).
Validação matemática, regras setoriais, arbitragem do Simples e sincronização normativa.
Garante conformidade com P0: zero network calls e tempo < 500ms por teste.
"""
import uuid
import pytest

from app.services.reforma_tributaria import (
    ReformaTributariaEngine,
    SectorRulesEngine,
    TransitionTimeline,
    CreditAnalyzer,
    SimplesDecisionEngine,
    AuditTrail,
    NormativeSyncService
)
from app.models.tenant import Tenant
from app.models.cliente import Cliente
from app.models.reforma_tributaria import ClienteDossieReforma


def test_sector_rules_engine_cnae_matching():
    """Valida o enquadramento setorial automático por CNAE e alíquotas reduzidas."""
    # Hospital / Saúde -> 60% de desconto
    res_saude = SectorRulesEngine.calcular_aliquota_efetiva(26.50, setor_chave="SAUDE")
    assert res_saude["percentual_reducao"] == 60.00
    assert res_saude["aliquota_efetiva"] == 10.60
    assert SectorRulesEngine.identificar_setor_por_cnae("8610-1/01") == "SAUDE"

    # Educação -> 60% de desconto
    res_edu = SectorRulesEngine.calcular_aliquota_efetiva(26.50, setor_chave="EDUCACAO")
    assert res_edu["percentual_reducao"] == 60.00
    assert res_edu["aliquota_efetiva"] == 10.60
    assert SectorRulesEngine.identificar_setor_por_cnae("8513-9/00") == "EDUCACAO"

    # Sociedade Uniprofissional (Advocacia) -> 30% de desconto
    res_adv = SectorRulesEngine.calcular_aliquota_efetiva(26.50, setor_chave="PROFISSAO_REGULAMENTADA")
    assert res_adv["percentual_reducao"] == 30.00
    assert res_adv["aliquota_efetiva"] == 18.55
    assert SectorRulesEngine.identificar_setor_por_cnae("6911-7/01") == "PROFISSAO_REGULAMENTADA"

    # Comércio Geral -> Sem redução
    res_geral = SectorRulesEngine.calcular_aliquota_efetiva(26.50, setor_chave="GERAL")
    assert res_geral["percentual_reducao"] == 0.00
    assert res_geral["aliquota_efetiva"] == 26.50


def test_credit_analyzer_thermometer_and_breakeven():
    """Testa termômetro de insumos vs folha e cálculo de ponto de equilíbrio."""
    # Empresa intensiva em folha (70% folha)
    res_termometro = CreditAnalyzer.analisar_termometro_folha_vs_insumos(
        despesas_insumos_com_credito=300000.0,
        despesas_folha_salarios=700000.0
    )
    assert res_termometro["classificacao_risco"] == "ALTO_RISCO"
    assert res_termometro["nivel_sensibilidade"] == "ALTO_RISCO"
    assert res_termometro["proporcao_folha_pct"] == 70.00
    assert res_termometro["intensidade_insumos_percentual"] == res_termometro["proporcao_insumos_pct"]
    assert res_termometro["intensidade_insumos_percentual"] == 30.00
    assert res_termometro["diagnostico_estrategico"] == res_termometro["diagnostico"]

    # Break-even (Caso Déficit)
    res_be = CreditAnalyzer.calcular_ponto_equilibrio(
        faturamento_anual=1000000.0,
        imposto_atual_anual=86500.0,   # 8.65% Presumido
        aliquota_efetiva_futura=26.50, # 26.5% Geral
        creditos_atuais_apurados=50000.0
    )
    # Imposto bruto futuro = 265.000, créditos atuais = 50.000 -> Imposto líq = 215.000
    # Delta = 215.000 - 86.500 = 128.500
    assert res_be["imposto_bruto_futuro"] == 265000.00
    assert res_be["imposto_liquido_futuro"] == 215000.00
    assert res_be["reajuste_preco_necessario_pct"] == 12.85
    assert res_be["status_equilibrio"] == "DEFICIT"
    assert "Piso de Equilíbrio" in res_be["explicacao_didatica"]

    # Break-even (Caso Superávit / Zona de Conforto)
    res_be_sup = CreditAnalyzer.calcular_ponto_equilibrio(
        faturamento_anual=33281916.33,
        imposto_atual_anual=2213247.44,
        aliquota_efetiva_futura=10.60,
        creditos_atuais_apurados=3340023.55,
        aliquota_media_credito_compras=21.52,
        compras_reais_apuradas=15520194.92
    )
    assert res_be_sup["status_equilibrio"] == "SUPERAVIT"
    assert res_be_sup["razao_cobertura_pct"] > 200.0
    assert res_be_sup["margem_seguranca_pct"] > 100.0
    assert "margem de segurança" in res_be_sup["explicacao_didatica"]


def test_simples_decision_engine_arbitration():
    """Valida a arbitragem algorítmica entre Simples Tradicional e Simples Misto."""
    # Caso 1: Empresa voltada para B2C (80% consumidor final) -> Tradicional é melhor
    res_b2c = SimplesDecisionEngine.avaliar_cenarios_simples(
        faturamento_anual=500000.0,
        aliquota_das_atual=10.0,
        percentual_b2b=20.0,
        compras_anuais_com_credito=100000.0
    )
    assert res_b2c["recomendacao"] == "SIMPLES_TRADICIONAL"
    assert res_b2c["opcao_recomendada"] == "TRADICIONAL"
    assert res_b2c["cenario_tradicional"]["custo_tributario_total"] == 50000.00
    assert res_b2c["cenario_misto"]["custo_tributario_total"] > 0
    assert res_b2c["economia_tributaria_direta"] > 0
    assert res_b2c["risco_comercial_b2b"] == 0.0

    # Caso 2: Empresa B2B (85% para indústrias) e compras de insumos relevantes -> Misto é melhor
    res_b2b = SimplesDecisionEngine.avaliar_cenarios_simples(
        faturamento_anual=2000000.0,
        aliquota_das_atual=12.0,
        percentual_b2b=85.0,
        compras_anuais_com_credito=1200000.0
    )
    assert res_b2b["recomendacao"] == "SIMPLES_MISTO"
    assert res_b2b["opcao_recomendada"] == "MISTO"
    assert res_b2b["cenario_tradicional"]["custo_tributario_total"] == 240000.00
    assert res_b2b["cenario_misto"]["custo_tributario_total"] > 0
    assert res_b2b["risco_comercial_b2b"] > 0


def test_transition_timeline():
    """Verifica se os 8 anos da transição constitucional (2026 a 2033) são gerados corretamente."""
    curva = TransitionTimeline.gerar_curva_transicao(
        tributo_antigo_anual=100000.0,
        imposto_futuro_pleno_anual=150000.0
    )
    assert len(curva) == 8
    anos = [p["ano"] for p in curva]
    assert anos == [2026, 2027, 2028, 2029, 2030, 2031, 2032, 2033]
    assert curva[0]["total_recolher"] == 100000.00  # 2026
    assert curva[0]["valor_estimado_tributo"] == 100000.00
    assert curva[0]["aliquota_cbs_percentual"] == 0.90
    assert curva[0]["aliquota_ibs_percentual"] == 0.10
    assert curva[0]["percentual_extincao_tributos_antigos"] == 0.00

    # 2027 e 2028: CBS ajustada em -0,10 p.p. e IBS mantido em 0,10%
    assert curva[1]["ano"] == 2027
    assert curva[1]["aliquota_cbs_percentual"] == 8.70
    assert curva[1]["aliquota_ibs_percentual"] == 0.10
    assert curva[2]["ano"] == 2028
    assert curva[2]["aliquota_cbs_percentual"] == 8.70
    assert curva[2]["aliquota_ibs_percentual"] == 0.10

    assert curva[-1]["total_recolher"] == 150000.00 # 2033
    assert curva[-1]["valor_estimado_tributo"] == 150000.00
    assert curva[-1]["aliquota_cbs_percentual"] == 8.80
    assert curva[-1]["aliquota_ibs_percentual"] == 17.70
    assert curva[-1]["percentual_extincao_tributos_antigos"] == 100.00


def test_diagnostico_completo_hospital_lucro_presumido():
    """Teste completo ponta a ponta de um hospital no Lucro Presumido."""
    diag = ReformaTributariaEngine.calcular_diagnostico_completo(
        regime="LUCRO PRESUMIDO",
        faturamento_servicos=5000000.0,
        faturamento_produtos=0.0,
        compras_insumos_com_credito=1000000.0,
        despesas_folha_salarios=2000000.0,
        percentual_b2b=30.0,
        percentual_compras_simples=20.0,
        setor_chave="SAUDE",
        aliquota_iss_atual=5.0,
        aliquota_padrao_reforma=26.50
    )

    resumo = diag["resumo"]
    assert resumo["setor"] == "Serviços de Saúde e Hospitais"
    assert resumo["aliquota_efetiva_aplicada"] == 10.60
    assert resumo["faturamento_anual"] == 5000000.00

    # Imposto atual no Presumido: PIS (0.65%) + COFINS (3.00%) + ISS (5.00%) = 8.65% -> 432.500,00
    assert resumo["tributo_atual_anual"] == 432500.00

    # No novo modelo: Alíquota 10.60% sobre 5M = 530.000,00 bruto
    # Compras 1M (80% normal a 26.5% = 212k, 20% simples a 4.5% = 9k) = 221.000 crédito
    # Líquido = 530.000 - 221.000 = 309.000,00
    assert resumo["tributo_futuro_anual"] == 309000.00
    assert resumo["variacao_nominal_anual"] == -123500.00  # Economia de R$ 123.500/ano
    assert len(diag["memoria_calculo"]) == 7
    passo1 = diag["memoria_calculo"][0]
    assert passo1["passo"] == 1
    assert passo1["titulo"] == "Base de Cálculo Bruta do Exercício"
    assert "Art. 156-A" in passo1["fundamento_legal"]
    assert "Faturamento anual" in passo1["memoria_calculo"]
    assert "R$ 5.000.000,00" in passo1["subtotal"]


def test_normative_sync_service(db):
    """Testa a sincronização automática de normas e detecção de clientes na carteira."""
    tenant_id = uuid.uuid4()
    tenant = Tenant(id=tenant_id, razao_social="Escritório Teste Sync")
    db.add(tenant)

    cliente = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        cliente="Hospital Vida LTDA",
        cnpj="99.888.777/0001-11",
        regime="LUCRO PRESUMIDO",
        status="ATIVO"
    )
    db.add(cliente)

    dossie = ClienteDossieReforma(
        tenant_id=tenant_id,
        cliente_id=cliente.id,
        regime_apurado="LUCRO PRESUMIDO",
        setor_atuacao="SAUDE",
        faturamento_anual_total=3000000.0
    )
    db.add(dossie)
    db.commit()

    # Sincroniza normas
    relatorio = NormativeSyncService.sincronizar_parametros_oficiais(
        db=db,
        tenant_id=tenant_id,
        usuario_responsavel="Robô de Sincronização"
    )

    assert relatorio["status"] == "SUCESSO"
    assert relatorio["aliquota_cbs"] == 10.50
    assert relatorio["aliquota_ibs"] == 17.70
    assert relatorio["aliquota_padrao"] == 28.20
    assert relatorio["total_clientes_impactados"] == 1
    assert relatorio["clientes_impactados"][0]["cliente_id"] == str(cliente.id)


def test_credit_analyzer_com_mei_e_trava_alto_risco():
    """Valida o cálculo do CreditAnalyzer considerando compras MEI e acionamento da trava de ALTO_RISCO."""
    analise = CreditAnalyzer.analisar_termometro_folha_vs_insumos(
        despesas_insumos_com_credito=200000.0,
        despesas_folha_salarios=100000.0,
        percentual_compras_simples=20.0,            # R$ 40.000
        percentual_compras_mei_sem_credito=50.0     # R$ 100.000
    )

    # Custos totais = 300.000 (100k folha + 200k insumos)
    # Compras MEI = 100k (sem crédito), Simples = 40k (crédito restrito), Normal = 60k (crédito pleno)
    # Folha = 100k (sem crédito)
    # Total sem crédito pleno = Folha (100k) + MEI (100k) + Simples (40k) = 240.000 / 300.000 = 80.00%
    assert analise["classificacao_risco"] == "ALTO_RISCO"
    assert analise["proporcao_sem_credito_pct"] == 80.00
    assert "80.0%" in analise["diagnostico"]
    assert analise["insumos_mei_valor"] == 100000.0
    assert analise["insumos_simples_valor"] == 40000.0
    assert analise["insumos_normal_valor"] == 60000.0
    assert analise["folha_valor"] == 100000.0
    assert analise["custo_total_operacional"] == 300000.0

    # Valida cálculo de break-even (compras necessárias > 0 e calculadas sobre alíquota média ponderada)
    be = CreditAnalyzer.calcular_ponto_equilibrio(
        faturamento_anual=1000000.0,
        imposto_atual_anual=80000.0,
        aliquota_efetiva_futura=26.50,
        creditos_atuais_apurados=10000.0,
        aliquota_media_credito_compras=20.0
    )
    assert be["compras_necessarias_break_even"] > 0
    assert be["percentual_compras_sobre_receita"] > 0


def test_pdf_generator_com_secao_b2b_e_auditoria_a10():
    """Valida a emissão do PDF executivo contemplando a Seção 2 de custos e Seção 3 com auditoria B2B A10."""
    from app.services.reforma_tributaria.pdf_generator import ReformaPdfGenerator

    resultado_simulado = {
        "resumo": {
            "cliente_nome": "EMPRESA DE TESTE CONTABIL LTDA",
            "cnpj": "12.345.678/0001-99",
            "regime_apurado": "SIMPLES NACIONAL",
            "setor": "Serviços Contábeis e Advocatícios",
            "faturamento_anual": 1200000.0,
            "tributo_atual_anual": 120000.0,
            "tributo_futuro_anual": 180000.0,
            "variacao_nominal_anual": 60000.0,
            "variacao_percentual": 50.0,
            "aliquota_efetiva_aplicada": 18.55,
            "data_simulacao": "23/10/2026",
            "impacto_classificacao": "AUMENTO"
        },
        "indicadores_credito": {
            "classificacao_risco": "ALTO_RISCO",
            "percentual_sem_credito_pleno": 75.0,
            "mensagem_termometro": "Atenção: 75.00% dos custos operacionais não geram crédito pleno.",
            "resumo_custos": {
                "compras_regime_normal": 100000.0,
                "compras_simples": 100000.0,
                "compras_mei_sem_credito": 100000.0,
                "folha_salarios": 100000.0,
                "custo_total_operacional": 400000.0
            },
            "break_even": {
                "compras_necessarias_break_even": 226415.09,
                "percentual_compras_sobre_receita": 18.87
            }
        },
        "decisao_simples": {
            "recomendacao": "MIGRAR_REGIME_NORMAL",
            "percentual_b2b": 85.0,
            "aliquota_simples_credito": 4.5,
            "simples_tradicional": {
                "tributo_anual": 120000.0,
                "credito_repassado_cliente": 54000.0
            },
            "simples_hibrido": {
                "tributo_anual": 180000.0,
                "credito_repassado_cliente": 270300.0
            }
        },
        "origem_b2b": "A10_AUDITADO"
    }

    pdf_buffer = ReformaPdfGenerator.gerar_parecer_pdf(
        razao_social="EMPRESA DE TESTE CONTABIL LTDA",
        cnpj="12.345.678/0001-99",
        regime_atual="SIMPLES NACIONAL",
        cnae="6920-6/01",
        versao_parecer=1,
        resultado_apuracao=resultado_simulado
    )
    pdf_bytes = pdf_buffer.getvalue()
    assert isinstance(pdf_bytes, bytes)
    assert len(pdf_bytes) > 1000  # PDF estruturado gerado
    assert pdf_bytes.startswith(b"%PDF")


def test_pdf_generator_cnae_enriquecido_e_cabecalho_novo():
    """Valida o novo cabeçalho institucional e a exibição do CNAE com benefício setorial."""
    from app.services.reforma_tributaria.pdf_generator import ReformaPdfGenerator
    resultado_simulado = {
        "resumo": {
            "faturamento_anual": 1200000.0,
            "tributo_atual_anual": 72000.0,
            "tributo_futuro_anual": 65000.0,
            "variacao_nominal_anual": -7000.0,
            "variacao_percentual_imposto": -9.72,
            "carga_atual_percentual": 6.0,
            "carga_futura_percentual": 5.42
        }
    }

    # Caso 1: CNAE de Saúde com redução de 60%
    pdf_saude = ReformaPdfGenerator.gerar_parecer_pdf(
        razao_social="CLINICA MEDICA SAUDE TOTAL LTDA",
        cnpj="11.222.333/0001-44",
        regime_atual="LUCRO PRESUMIDO",
        cnae="8630-5/03",
        versao_parecer=2,
        resultado_apuracao=resultado_simulado,
        setor="SAUDE"
    )
    bytes_saude = pdf_saude.getvalue()
    assert len(bytes_saude) > 1000
    assert bytes_saude.startswith(b"%PDF")

    # Caso 2: CNAE None mas com setor informado
    pdf_setor = ReformaPdfGenerator.gerar_parecer_pdf(
        razao_social="ESCOLA FUTURO LTDA",
        cnpj="22.333.444/0001-55",
        regime_atual="SIMPLES NACIONAL",
        cnae=None,
        versao_parecer=1,
        resultado_apuracao=resultado_simulado,
        setor="EDUCACAO"
    )
    bytes_setor = pdf_setor.getvalue()
    assert len(bytes_setor) > 1000
    assert bytes_setor.startswith(b"%PDF")


def test_enquadramento_setorial_hospital_cnae_86101():
    """Valida que o CNAE 8610-1/01 (Hospital) retorna as chaves corretas para a UI pós-cálculo."""
    from app.services.reforma_tributaria.sector_rules_engine import SectorRulesEngine
    
    setor_chave = SectorRulesEngine.identificar_setor_por_cnae("8610-1/01")
    assert setor_chave == "SAUDE"
    
    info = SectorRulesEngine.calcular_aliquota_efetiva(26.50, setor_chave)
    assert info["setor"] == "SAUDE"
    assert info["percentual_reducao"] == 60.0
    assert info["aliquota_efetiva"] == 10.60
    # Validação estrita das chaves esperadas pela interface
    assert info["nome_regra"] == "Serviços de Saúde e Hospitais"
    assert "hospitalar" in info["descricao"].lower() or "saúde" in info["descricao"].lower()
    assert "132" in info["fundamento_legal"] or "68" in info["fundamento_legal"]


def test_lucro_real_setor_saude_pis_cofins_cumulativo_6_65():
    """
    Valida a aplicação do Art. 10, XXX da Lei nº 10.833/2003:
    Hospitais e serviços de saúde no Lucro Real permanecem no regime cumulativo (PIS 0,65% e COFINS 3,00%),
    resultando em carga atual de 6,65% com ISS de 3%.
    """
    from app.services.reforma_tributaria.engine import ReformaTributariaEngine

    diag = ReformaTributariaEngine.calcular_diagnostico_completo(
        regime="LUCRO REAL",
        faturamento_servicos=33281916.33,
        compras_insumos_com_credito=15520194.92,
        despesas_folha_salarios=13394565.48,
        setor_chave="SAUDE",
        aliquota_iss_atual=3.0,
        aliquota_padrao_reforma=26.50
    )

    resumo = diag["resumo"]
    det = diag["detalhamento_atual"]

    # Alíquota efetiva atual deve ser rigorosamente 6,65% (0,65% + 3,00% + 3,00%)
    assert resumo["carga_atual_percentual"] == 6.65
    assert det["modalidade_pis_cofins"] == "CUMULATIVO_SETORIAL"
    assert "10.833" in det["amparo_legal_pis_cofins"]
    assert det["pis"] == round(33281916.33 * 0.0065, 2)       # R$ 216.332,46
    assert det["cofins"] == round(33281916.33 * 0.0300, 2)    # R$ 998.457,49
    assert det["iss"] == round(33281916.33 * 0.0300, 2)       # R$ 998.457,49
    assert det["total_tributos_atuais"] == 2213247.44


def test_pdf_generator_com_cronograma_transicao_e_impacto_anual():
    """Valida a renderização do PDF com o quadro de transição contendo a nova coluna de Impacto Anual (Ganho/Perda)."""
    from app.services.reforma_tributaria.pdf_generator import ReformaPdfGenerator
    from app.services.reforma_tributaria.transition_timeline import TransitionTimeline

    tributo_antigo = 2213247.44
    imposto_futuro = 2500000.00
    cronograma = TransitionTimeline.gerar_curva_transicao(
        tributo_antigo_anual=tributo_antigo,
        imposto_futuro_pleno_anual=imposto_futuro,
        pis_cofins_atual=1214789.95,
        icms_iss_atual=998457.49,
        aliquota_efetiva_futura=10.60
    )

    resultado_simulado = {
        "resumo": {
            "faturamento_anual": 33281916.33,
            "tributo_atual_anual": tributo_antigo,
            "tributo_futuro_anual": imposto_futuro,
            "variacao_nominal_anual": imposto_futuro - tributo_antigo,
            "variacao_percentual_imposto": ((imposto_futuro - tributo_antigo) / tributo_antigo) * 100.0,
            "carga_atual_percentual": 6.65,
            "carga_futura_percentual": 7.51
        },
        "cronograma_transicao": cronograma
    }

    pdf_buffer = ReformaPdfGenerator.gerar_parecer_pdf(
        razao_social="HOSPITAL TESTE REGIONAL LTDA",
        cnpj="44.555.666/0001-77",
        regime_atual="LUCRO REAL",
        cnae="8610-1/01",
        versao_parecer=3,
        resultado_apuracao=resultado_simulado,
        setor="SAUDE"
    )

    pdf_bytes = pdf_buffer.getvalue()
    assert isinstance(pdf_bytes, bytes)
    assert len(pdf_bytes) > 2000
    assert pdf_bytes.startswith(b"%PDF")


def test_golden_matrix_arquetipos_fiscais():
    """
    MATRIZ DE ARQUÉTIPOS FISCAIS (GOLDEN TEST MATRIX):
    Garante que cada perfil tributário (Simples, Presumido, Real com/sem ICMS/ISS/Setorial)
    opere de forma 100% isolada e determinística, sem interferência mútua.
    """
    # 1. Arquétipo A: Hospital no Lucro Real (Serviços puros, ISS, Cumulativo Setorial, -60%)
    res_a = ReformaTributariaEngine.calcular_diagnostico_completo(
        regime="LUCRO REAL",
        faturamento_servicos=33281916.33,
        faturamento_produtos=0.0,
        compras_insumos_com_credito=15520194.92,
        despesas_folha_salarios=13394565.48,
        cnae="8610-1/01",
        aliquota_iss_atual=3.0,
        aliquota_padrao_reforma=26.50
    )
    assert res_a["perfil_fiscal"]["modalidade_pis_cofins"] == "CUMULATIVO_SETORIAL"
    assert res_a["perfil_fiscal"]["tem_servicos"] is True
    assert res_a["perfil_fiscal"]["tem_produtos"] is False
    assert res_a["perfil_fiscal"]["tem_iss"] is True
    assert res_a["perfil_fiscal"]["tem_icms"] is False
    assert res_a["resumo"]["aliquota_efetiva_aplicada"] == 10.60
    assert res_a["resumo"]["variacao_nominal_anual"] < 0  # Economia expressiva

    # 2. Arquétipo B: Comércio Varejista no Simples Nacional (Produtos puros, ICMS via DAS, sem ISS)
    res_b = ReformaTributariaEngine.calcular_diagnostico_completo(
        regime="SIMPLES NACIONAL",
        faturamento_servicos=0.0,
        faturamento_produtos=1200000.0,
        compras_insumos_com_credito=600000.0,
        despesas_folha_salarios=200000.0,
        aliquota_das_atual=9.50,
        percentual_b2b=10.0  # Varejo B2C
    )
    assert res_b["perfil_fiscal"]["regime"] == "SIMPLES NACIONAL"
    assert res_b["perfil_fiscal"]["modalidade_pis_cofins"] == "UNIFICADO_DAS"
    assert res_b["perfil_fiscal"]["tem_produtos"] is True
    assert res_b["perfil_fiscal"]["tem_servicos"] is False
    assert res_b["decisao_simples"] is not None
    assert res_b["decisao_simples"]["opcao_recomendada"] == "TRADICIONAL"

    # 3. Arquétipo C: Software House no Lucro Presumido (Serviços B2B, ISS, PIS 0,65% + COFINS 3,00%)
    res_c = ReformaTributariaEngine.calcular_diagnostico_completo(
        regime="LUCRO PRESUMIDO",
        faturamento_servicos=2400000.0,
        faturamento_produtos=0.0,
        compras_insumos_com_credito=300000.0,
        despesas_folha_salarios=1200000.0,
        aliquota_iss_atual=5.0
    )
    assert res_c["perfil_fiscal"]["regime"] == "LUCRO PRESUMIDO"
    assert res_c["perfil_fiscal"]["modalidade_pis_cofins"] == "CUMULATIVO_GERAL"
    # Tributos atuais: PIS (15.600) + COFINS (72.000) + ISS 5% (120.000) = 207.600
    assert res_c["detalhamento_atual"]["pis_cofins"] == 87600.0
    assert res_c["detalhamento_atual"]["iss"] == 120000.0
    assert res_c["detalhamento_atual"]["icms"] == 0.0

    # 4. Arquétipo D: Indústria no Lucro Real (Mercadorias B2B, ICMS, PIS/COFINS Não-cumulativo 9,25% com crédito)
    res_d = ReformaTributariaEngine.calcular_diagnostico_completo(
        regime="LUCRO REAL",
        faturamento_servicos=0.0,
        faturamento_produtos=10000000.0,
        compras_insumos_com_credito=6000000.0,
        despesas_folha_salarios=2000000.0,
        aliquota_icms_atual=18.0,
        setor_chave="GERAL"
    )
    assert res_d["perfil_fiscal"]["regime"] == "LUCRO REAL"
    assert res_d["perfil_fiscal"]["modalidade_pis_cofins"] == "NAO_CUMULATIVO_PLENO"
    assert res_d["perfil_fiscal"]["tem_produtos"] is True
    assert res_d["perfil_fiscal"]["tem_servicos"] is False
    assert res_d["detalhamento_atual"]["icms"] == 1800000.0
    assert res_d["detalhamento_atual"]["iss"] == 0.0
    # PIS débito (165k) - crédito (99k) = 66k; COFINS débito (760k) - crédito (456k) = 304k -> PIS/COFINS = 370k
    assert res_d["detalhamento_atual"]["pis_cofins"] == 370000.0


def test_auditoria_fornecedores_aliquota_simples_e_memoria_aberta():
    """Valida a apuração de crédito do Simples a 4.5%, fórmula aberta no Passo 5 e expurgo de boilerplate no Passo 7."""
    res = ReformaTributariaEngine.calcular_diagnostico_completo(
        regime="LUCRO PRESUMIDO",
        faturamento_servicos=0.0,
        faturamento_produtos=10000000.0,
        compras_insumos_com_credito=4000000.0,
        despesas_folha_salarios=1500000.0,
        percentual_compras_simples=25.0,  # 1M do Simples, 3M do Normal
        aliquota_icms_atual=12.0
    )

    # 1. Auditoria de fornecedores com Simples Nacional a 4.5%
    auditoria = res["indicadores_credito"]["auditoria_fornecedores"]
    assert auditoria["aliquota_media_credito_simples"] == 4.50
    assert auditoria["compras_simples"] == 1000000.0
    assert auditoria["compras_normal"] == 3000000.0
    # Crédito Normal (3M x 26.5% = 795k) + Crédito Simples (1M x 4.5% = 45k) = 840.000,00
    assert auditoria["credito_real_apurado"] == 840000.0

    # 2. Ponto de Equilíbrio considerando o Regime Normal
    be = res["indicadores_credito"]["ponto_equilibrio"]
    assert be["aliquota_regime_normal_break_even"] == 26.50
    assert "Regime Normal (26.50% de crédito)" in be["explicacao_didatica"]

    # 3. Memorial de Cálculo (Passo 5 com fórmula aberta contendo valores base e Passo 7 limpo)
    passos = {p["passo"]: p for p in res["memoria_calculo"]}
    passo5 = passos[5]
    assert "R$ 795.000,00 (26.50% s/ R$ 3.000.000,00 - Aquisições do Regime Normal)" in passo5["formula"]
    assert "R$ 45.000,00 (4.50% s/ R$ 1.000.000,00 - Aquisições do Simples Nacional)" in passo5["formula"]
    assert "R$ 840.000,00" in passo5["subtotal"]

    passo7 = passos[7]
    assert "Simples Nacional" not in passo7["memoria_calculo"]
    assert "DAS" not in passo7["memoria_calculo"]
    assert "LUCRO PRESUMIDO" in passo7["memoria_calculo"]


def test_memorial_passo5_apenas_regime_normal_exibe_base():
    """Valida que o Passo 5 exibe o valor base das aquisições quando há apenas Regime Normal."""
    res = ReformaTributariaEngine.calcular_diagnostico_completo(
        regime="LUCRO PRESUMIDO",
        faturamento_servicos=16572537.95,
        compras_insumos_com_credito=4888775.55,
        aliquota_padrao_reforma=28.20,
        percentual_compras_simples=0.0,
        setor_chave="GERAL",
    )
    passos = {p["passo"]: p for p in res["memoria_calculo"]}
    passo5 = passos[5]
    assert passo5["formula"] == "R$ 1.378.634,71 (28.20% s/ R$ 4.888.775,55 - Aquisições do Regime Normal)"


