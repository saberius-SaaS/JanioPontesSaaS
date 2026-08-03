import os
import sys
from sqlalchemy import create_engine, text

# Setup database session
DATABASE_URL = "postgresql://app_user:AppUser%40%402026@35.196.169.166:5432/postgres"
engine = create_engine(DATABASE_URL)

with engine.connect() as conn:
    # Check what tables exist and count records
    for table in ["clientes", "solicitacoes_recorrentes", "tenants"]:
        res = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
        print(f"Tabela {table}: {res} registros")
        
    print("\n--- Amostra da tabela clientes ---")
    res_cli = conn.execute(text("SELECT id, cliente, status, tenant_id FROM clientes LIMIT 10")).fetchall()
    for row in res_cli:
        print(row)
