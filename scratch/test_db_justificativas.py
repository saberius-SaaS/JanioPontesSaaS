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
    
    print("Verificando se tabela tickets_justificativa existe e quais são as colunas:")
    columns = db.execute(text("""
        SELECT column_name, data_type 
        FROM information_schema.columns 
        WHERE table_name = 'tickets_justificativa';
    """)).fetchall()
    
    if not columns:
        print("Tabela tickets_justificativa NÃO existe!")
    else:
        for c in columns:
            print(f"Col: {c.column_name} ({c.data_type})")
            
    print("\nVerificando colunas isento_penalidade nas tabelas de tarefas:")
    for t in ["tarefas", "historico_tarefas"]:
        res = db.execute(text(f"""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = '{t}' AND column_name = 'isento_penalidade';
        """)).fetchall()
        print(f"Tabela {t} col isento_penalidade: {res}")
        
    print("\nTentando fazer um query simples na tabela:")
    tickets = db.execute(text("SELECT COUNT(*) FROM tickets_justificativa;")).scalar()
    print(f"Total tickets no BD: {tickets}")
except Exception as e:
    print("ERRO:", e)
finally:
    db.close()
