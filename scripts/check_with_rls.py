import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from urllib.parse import quote_plus

load_dotenv(override=True)
pwd = quote_plus(os.getenv("DB_PASSWORD", ""))
host = os.getenv("DB_HOST")
url = f"postgresql://{os.getenv('DB_USER')}:{pwd}@{host}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}"

engine = create_engine(url)

with engine.connect() as conn:
    print("=== EXECUTANDO COM BYPASS RLS ===")
    conn.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    cnt_cli = conn.execute(text("SELECT count(*) FROM clientes")).scalar()
    cnt_tar = conn.execute(text("SELECT count(*) FROM tarefas")).scalar()
    
    print(f"Clientes no Cloud SQL: {cnt_cli}")
    print(f"Tarefas no Cloud SQL: {cnt_tar}")

    if cnt_tar > 0:
        dups = conn.execute(text("""
            SELECT cliente_id, mes_ano, obrigacao_id, count(*)
            FROM tarefas
            WHERE status IN ('PENDENTE', 'ATRASADO')
            GROUP BY cliente_id, mes_ano, obrigacao_id
            HAVING count(*) > 1
        """)).fetchall()
        print(f"Duplicados no Cloud SQL: {len(dups)}")
        for d in dups:
            print("Duplicado:", d)
