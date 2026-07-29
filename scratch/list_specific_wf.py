"""Diagnóstico completo dos Workflows que geraram tarefas para DAE_ICMS_SN ou de alguma outra forma geraram 'ENVIR'."""
from sqlalchemy import text
from app.database import SessionLocal

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

print("=" * 60)
print("HISTÓRICO DO EVENTO 'DAE_ICMS_SN'")
print("=" * 60)
# Vamos buscar o workflow correspondente a DAE_ICMS_SN se existir na tabela operacional/workflows
# ou ver se o erro vem do endpoint de alteração de tarefa/revisão.
rows = db.execute(text(
    "SELECT id, fase_atual, proxima_fase, acao FROM workflows WHERE fase_atual ILIKE '%DAE_ICMS_SN%' OR proxima_fase ILIKE '%DAE_ICMS_SN%'"
)).fetchall()
print(f"Total nos workflows: {len(rows)}")
for r in rows:
    print(r)

db.close()
