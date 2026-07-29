"""Pesquisa detalhada em regras_obrigacoes para ver se há strings similares ou espúrias."""
from sqlalchemy import text
from app.database import SessionLocal

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

print("=" * 60)
print("REGRAS CADASTRADAS (Todas as obrigações e suas ações)")
print("=" * 60)
rows = db.execute(text(
    "SELECT id, obrigacao, acao, status FROM regras_obrigacoes ORDER BY obrigacao"
)).fetchall()
for r in rows:
    print(f"  ID={r[0]} | Obrigação={r[1]} | Ação='{r[2]}' | Status={r[3]}")

db.close()
