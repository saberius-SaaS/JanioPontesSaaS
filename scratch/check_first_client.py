import os
import sys
from sqlalchemy import create_engine, text

# Setup database session
DATABASE_URL = "postgresql://app_user:AppUser%40%402026@35.196.169.166:5432/postgres"
engine = create_engine(DATABASE_URL)

with engine.connect() as conn:
    # Check bypass RLS
    conn.execute(text("SET app.bypass_rls = 'on';"))
    
    # 1. Qual é o primeiro cliente retornado por models.Cliente.first()?
    primeiro_cliente = conn.execute(text("SELECT id, cliente, tenant_id FROM clientes LIMIT 1")).fetchone()
    print(f"Primeiro cliente retornado: {primeiro_cliente}")
    
    # 2. Quais tenants existem?
    tenants = conn.execute(text("SELECT id, razao_social FROM tenants")).fetchall()
    print(f"Tenants: {tenants}")
