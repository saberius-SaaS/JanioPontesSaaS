from sqlalchemy import text
from app.database import SessionLocal
from app.models import Usuario

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on'"))
users = db.query(Usuario.nome, Usuario.email, Usuario.id).all()
for u in users:
    print(f"Nome: {u.nome}, Email: {u.email}")
db.close()
