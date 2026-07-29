"""Diagnóstico detalhado dos Workflows no Banco de Dados."""
from sqlalchemy import text
from app.database import SessionLocal

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

print("=" * 60)
print("WORKFLOWS CADASTRADOS")
print("=" * 60)
rows = db.execute(text(
    "SELECT id, fase_atual, proxima_fase, acao, departamento FROM workflows"
)).fetchall()
for r in rows:
    print(f"  ID={r[0]} | FaseAtual='{r[1]}' | ProxFase='{r[2]}' | Ação='{r[3]}' | Depto='{r[4]}'")

db.close()
