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
from app.models import SolicitacaoRecorrente, Cliente, Tenant

print("--- Tenants Cadastrados ---")
tenants = db.query(Tenant).all()
for t in tenants:
    print(f"ID: {t.id} | Nome: {t.razao_social}")

print("\n--- Todos os Clientes ---")
clientes = db.query(Cliente).all()
for c in clientes:
    print(f"ID: {c.id} | Nome: {c.cliente} | Tenant: {c.tenant_id}")

print("\n--- Todas as Regras Recorrentes ---")
regras = db.query(SolicitacaoRecorrente).all()
for r in regras:
    print(f"ID: {r.id} | ClienteID: {r.cliente_id} | Dia Geracao: {r.dia_geracao} | Titulo: {r.titulo_template} | Tenant: {r.tenant_id}")
