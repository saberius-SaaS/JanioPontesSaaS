"""Encontra todos os logs do sistema que possam nos dar uma pista sobre a gravação do DAE_ICMS_SN ou da ação ENVIR."""
from sqlalchemy import text
from app.database import SessionLocal

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

print("=" * 60)
print("LOGS DO SISTEMA RELACIONADOS A ENVIR OU DAE_ICMS_SN")
print("=" * 60)
rows = db.execute(text(
    "SELECT data, email, acao, detalhes FROM logs_sistema WHERE detalhes ILIKE '%ENVIR%' OR detalhes ILIKE '%DAE_ICMS_SN%' ORDER BY data DESC LIMIT 100"
)).fetchall()
print(f"Total de logs: {len(rows)}")
for r in rows:
    print(f"  {r[0]} | {r[1]} | {r[2]} | {r[3][:100]}")

db.close()
