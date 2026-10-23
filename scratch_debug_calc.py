from app.services.reforma_tributaria.engine import ReformaTributariaEngine
from app.services.reforma_tributaria.credit_analyzer import CreditAnalyzer

# Parametros do Hospital Sao Marcos
res = ReformaTributariaEngine.calcular_diagnostico_completo(
    regime="LUCRO REAL",
    faturamento_servicos=2350733.55,
    faturamento_produtos=0.0,
    compras_insumos_com_credito=19386512.09,
    despesas_folha_salarios=16457287.47,
    percentual_b2b=50.0,
    percentual_compras_simples=30.0,
    percentual_compras_mei_sem_credito=0.0,
    setor_chave="SAUDE",
    cnae="8610-1/01",
    aliquota_iss_atual=5.0,
    aliquota_icms_atual=18.0,
    aliquota_das_atual=10.0,
    aliquota_padrao_reforma=26.50
)

print("RESUMO:")
for k, v in res["resumo"].items():
    print(f"  {k}: {v}")

print("\nDETALHAMENTO ATUAL:")
for k, v in res["detalhamento_atual"].items():
    print(f"  {k}: {v}")

print("\nDETALHAMENTO FUTURO:")
for k, v in res["detalhamento_futuro"].items():
    print(f"  {k}: {v}")

print("\nINDICADORES CREDITO:")
for k, v in res["indicadores_credito"].items():
    print(f"  {k}: {v}")
