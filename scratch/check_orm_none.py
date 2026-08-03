import os
import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Setup database session
DATABASE_URL = "postgresql://app_user:AppUser%40%402026@35.196.169.166:5432/postgres"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
db = SessionLocal()
db.info["bypass_rls"] = True

# Import models
sys.path.append(os.path.abspath("."))
from app.models import Cliente

# Vamos fazer a mesma query que o ORM faz:
# cliente = db.query(Cliente).filter(Cliente.id == regra.cliente_id).first()
# com o id de um cliente que sabemos que existe, ex: '67ce6ca9-3841-4d44-aea6-a25394991a51'
cid = '67ce6ca9-3841-4d44-aea6-a25394991a51'
print(f"Buscando cliente_id={cid} no ORM...")
cli = db.query(Cliente).filter(Cliente.id == cid).first()
print(f"ORM Cliente retornado: {cli}")

# Se for None, por que? Vamos ver o SQL cru correspondente a essa busca
from sqlalchemy import text
with engine.connect() as conn:
    conn.execute(text("SET app.bypass_rls = 'on';"))
    res = conn.execute(text("SELECT id, cliente FROM clientes WHERE id = :cid"), {"cid": cid}).fetchone()
    print(f"SQL Cru retornado: {res}")
