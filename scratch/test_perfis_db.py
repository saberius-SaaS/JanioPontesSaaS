import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from urllib.parse import quote_plus
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

DB_USER = "app_user"
DB_PASSWORD = quote_plus("AppUser@@2026")
DB_NAME = "postgres"
DB_HOST = "35.196.169.166"
DB_PORT = "5432"

url = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(url)
Session = sessionmaker(bind=engine)
db = Session()

try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    print("Verificando se tabela perfis existe e quais são as colunas:")
    columns = db.execute(text("""
        SELECT column_name, data_type 
        FROM information_schema.columns 
        WHERE table_name = 'perfis';
    """)).fetchall()
    
    if not columns:
        print("Tabela perfis NÃO existe!")
    else:
        for c in columns:
            print(f"Col: {c.column_name} ({c.data_type})")
            
    print("\nTentando fazer um query simples na tabela perfis:")
    perfis_count = db.execute(text("SELECT COUNT(*) FROM perfis;")).scalar()
    print(f"Total perfis no BD: {perfis_count}")
except Exception as e:
    print("ERRO:", e)
finally:
    db.close()
