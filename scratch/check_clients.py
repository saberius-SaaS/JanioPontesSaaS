import os
import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Setup database session
DATABASE_URL = "postgresql://app_user:AppUser%40%402026@35.196.169.166:5432/postgres"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
db = SessionLocal()

# Import models
sys.path.append(os.path.abspath("."))
from app.models import Cliente

print("--- Clientes Cadastrados (Apenas os 15 primeiros) ---")
clientes = db.query(Cliente).limit(15).all()
for c in clientes:
    print(f"ID: {c.id} | Nome: {c.cliente} | ID_Legado: {getattr(c, 'id_legado', 'N/A')}")
