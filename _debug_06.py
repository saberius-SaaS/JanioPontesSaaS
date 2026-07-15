from sqlalchemy import text, extract
from app.database import SessionLocal
from app.models import Protocolo

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on'"))

protocolos_06 = db.query(Protocolo.responsavel).filter(
    extract('month', Protocolo.data) == 6,
    extract('year', Protocolo.data) == 2026
).distinct().all()

print("=== Protocolo.responsavel (Jun/2026) ===")
for p in protocolos_06:
    print(f"  '{p[0]}'")

db.close()
