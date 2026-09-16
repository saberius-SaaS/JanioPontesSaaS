import sys
import os
from sqlalchemy import text, inspect

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import SessionLocal, engine

def check_processos_tables():
    db = SessionLocal()
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        print(f"Tabelas existentes no banco: {len(tables)} tabelas")
        
        has_processos = "processos_internos" in tables
        has_atuacoes = "processo_atuacoes" in tables
        
        print(f"Table 'processos_internos' existe? {has_processos}")
        print(f"Table 'processo_atuacoes' existe? {has_atuacoes}")

        if has_processos:
            res = db.execute(text("SELECT count(*) FROM processos_internos;")).scalar()
            print(f"Contagem em processos_internos: {res}")
            
        if has_atuacoes:
            res = db.execute(text("SELECT count(*) FROM processo_atuacoes;")).scalar()
            print(f"Contagem em processo_atuacoes: {res}")

    except Exception as e:
        print(f"Erro ao verificar banco: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()

if __name__ == "__main__":
    check_processos_tables()
