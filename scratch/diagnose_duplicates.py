from sqlalchemy import text
from app.database import SessionLocal
from app.models import Tarefa

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

print("--- DETALHES DAS TAREFAS DE JANIO PONTES ---")
tarefas = db.query(Tarefa).filter(Tarefa.cliente.ilike("%JANIO PONTES%")).all()
for t in tarefas:
    print(f"ID: {t.id} | Cliente: {t.cliente} | ClienteID: {t.cliente_id} | Obrigacao: {t.obrigacao} | MesAno: {t.mes_ano} | Status: {t.status} | ID_Controle: {t.id_controle} | Tenant: {t.tenant_id}")

db.close()
