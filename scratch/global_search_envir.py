"""Procura em todo o banco de dados onde possa existir o valor 'ENVIR'."""
from sqlalchemy import text
from app.database import SessionLocal

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

# Obter todas as tabelas
tables = db.execute(text(
    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
)).fetchall()

for t in tables:
    table = t[0]
    # Obter colunas text/varchar
    cols = db.execute(text(
        f"SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = '{table}' AND data_type IN ('character varying', 'text')"
    )).fetchall()
    
    for c in cols:
        col = c[0]
        try:
            cnt = db.execute(text(
                f"SELECT COUNT(*) FROM {table} WHERE {col} = 'ENVIR' OR {col} = 'envir'"
            )).scalar()
            if cnt > 0:
                print(f"Encontrado na tabela '{table}', coluna '{col}': {cnt} registros")
        except Exception:
            pass

db.close()
