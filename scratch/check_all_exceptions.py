from sqlalchemy import text
from app.database import SessionLocal
from app.models import Cliente

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

print("--- CLIENTES COM EXCEÇÕES ---")
clientes = db.query(Cliente).filter(Cliente.excecoes != None, Cliente.excecoes != "").all()
for c in clientes:
    print(f"ID: {c.id} | Cliente: {c.cliente} | Excecoes: {c.excecoes}")

db.close()
