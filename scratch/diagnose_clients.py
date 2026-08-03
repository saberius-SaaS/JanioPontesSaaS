from sqlalchemy import text
from app.database import SessionLocal
from app.models import Cliente, RegraObrigacao, Tarefa

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

print("--- CLIENTES ---")
clientes = db.query(Cliente).filter(
    (Cliente.cliente.ilike("%JANIO PONTES%")) | (Cliente.cliente.ilike("%BORGES%"))
).all()
for c in clientes:
    print(f"ID: {c.id} | Nome: {c.cliente} | Regime: {c.regime} | Perfis: {c.perfis_ativos} | Excecoes: {c.excecoes} | Status: {c.status} | Tenant: {c.tenant_id} | Entrada: {c.data_entrada}")

print("\n--- REGRAS ---")
regras = db.query(RegraObrigacao).all()
for r in regras:
    if "INFORMAR_ALIQ_SN" in r.obrigacao or "MATERIAL_ESCRITORIO" in r.obrigacao:
        print(f"ID: {r.id} | Obrigacao: {r.obrigacao} | Grupo: {r.grupo_regra} | Regime: {r.regime} | Status: {r.status} | Tenant: {r.tenant_id}")

print("\n--- TAREFAS ATUAIS ---")
for c in clientes:
    tarefas = db.query(Tarefa).filter(Tarefa.cliente_id == c.id).all()
    print(f"\nCliente: {c.cliente}")
    for t in tarefas:
        print(f"  Tarefa ID: {t.id} | Mes/Ano: {t.mes_ano} | Obrigacao: {t.obrigacao} | Status: {t.status} | Responsavel: {t.responsavel}")

db.close()
