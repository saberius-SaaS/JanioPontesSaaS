import os
import sys
from sqlalchemy import create_engine, text

# Setup database session
DATABASE_URL = "postgresql://app_user:AppUser%40%402026@35.196.169.166:5432/postgres"
engine = create_engine(DATABASE_URL)

with engine.connect() as conn:
    # Query without any bypass RLS settings
    print("--- Sem bypass RLS ---")
    try:
        res = conn.execute(text("SELECT COUNT(*) FROM clientes")).scalar()
        print(f"Clientes: {res}")
    except Exception as e:
        print(f"Erro: {e}")
        
    print("\n--- Com bypass RLS ---")
    try:
        conn.execute(text("SET app.bypass_rls = 'on';"))
        res = conn.execute(text("SELECT COUNT(*) FROM clientes")).scalar()
        print(f"Clientes: {res}")
    except Exception as e:
        print(f"Erro: {e}")

    print("\n--- Com SET LOCAL app.bypass_rls = 'on' dentro de transacao ---")
    try:
        with conn.begin():
            conn.execute(text("SET LOCAL app.bypass_rls = 'on';"))
            res = conn.execute(text("SELECT COUNT(*) FROM clientes")).scalar()
            print(f"Clientes: {res}")
            
            # List some client IDs and names if we got them
            if res > 0:
                res_cli = conn.execute(text("SELECT id, cliente FROM clientes LIMIT 10")).fetchall()
                for row in res_cli:
                    print(row)
    except Exception as e:
        print(f"Erro: {e}")
