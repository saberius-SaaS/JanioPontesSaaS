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
from app.models import SolicitacaoRecorrente, Cliente, Solicitacao

# Check all active rules
print("--- Regras Ativas Cadastradas ---")
regras = db.query(SolicitacaoRecorrente).filter(SolicitacaoRecorrente.ativo == True).all()
for r in regras:
    print(f"ID: {r.id} | ClienteID: {r.cliente_id} | Dia Geracao: {r.dia_geracao} | Titulo: {r.titulo_template}")

# Check clients related to these rules
print("\n--- Clientes Relacionados ---")
for r in regras:
    cliente = db.query(Cliente).filter(Cliente.id == r.cliente_id).first()
    if cliente:
        print(f"Regra Cliente: {cliente.cliente} (ID: {cliente.id}) | Ativo: {cliente.status} | Tenant: {cliente.tenant_id}")
    else:
        print(f"Regra ID {r.id} -> Cliente {r.cliente_id} NÃO ENCONTRADO no banco de dados!")
