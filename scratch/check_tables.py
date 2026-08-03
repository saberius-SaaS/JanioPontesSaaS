import os
import sys
from sqlalchemy import create_engine, text

# Setup database session
DATABASE_URL = "postgresql://app_user:AppUser%40%402026@35.196.169.166:5432/postgres"
engine = create_engine(DATABASE_URL)

with engine.connect() as conn:
    # Let's list all tables in the database to make sure we are looking at the right place
    print("--- Tabelas no Banco de Dados ---")
    res = conn.execute(text("""
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = 'public'
    """)).fetchall()
    for row in res:
        print(row[0])
