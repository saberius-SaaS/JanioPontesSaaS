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
    assert res_termometro["proporcao_folha_pct"] == 70.00

    # Break-even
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
    # Compras 1M (80% normal a 26.5% = 212k, 20% simples a 5% = 10k) = 222.000 crédito
    # Líquido = 530.000 - 222.000 = 308.000,00
    assert resumo["tributo_futuro_anual"] == 308000.00
    assert resumo["variacao_nominal_anual"] == -124500.00  # Economia de R$ 124.500/ano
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
    assert relatorio["aliquota_padrao"] == 26.50
    assert relatorio["total_clientes_impactados"] == 1
    assert relatorio["clientes_impactados"][0]["cliente_id"] == str(cliente.id)
