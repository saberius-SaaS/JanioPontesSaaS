import os
import sys
from sqlalchemy import create_engine, text

# Setup database session
DATABASE_URL = "postgresql://app_user:AppUser%40%402026@35.196.169.166:5432/postgres"
engine = create_engine(DATABASE_URL)

with engine.connect() as conn:
    # Check bypass RLS
    conn.execute(text("SET app.bypass_rls = 'on';"))
    
    # Let's count how many solicitacoes exist for tenant_id = 'fb5a8b2d-be4a-43b9-b72e-2b1d080e3c2e'
    res = conn.execute(text("""
        SELECT COUNT(*), status
        FROM solicitacoes 
        WHERE tenant_id = 'fb5a8b2d-be4a-43b9-b72e-2b1d080e3c2e'
          AND data >= '2026-08-03 00:00:00'
        GROUP BY status
    """)).fetchall()
    print("Solicitações criadas hoje no tenant:")
    for row in res:
        print(row)
        
    print("\nDetalhes das solicitações criadas hoje:")
    details = conn.execute(text("""
        SELECT id, cliente, data, pedido 
        FROM solicitacoes 
        WHERE tenant_id = 'fb5a8b2d-be4a-43b9-b72e-2b1d080e3c2e'
          AND data >= '2026-08-03 00:00:00'
    """)).fetchall()
    for row in details:
        print(f"ID: {row[0]} | Cliente: {row[1]} | Data: {row[2]} | Pedido: {row[3][:80]}")
