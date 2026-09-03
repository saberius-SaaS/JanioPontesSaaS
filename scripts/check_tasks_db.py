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
    print("--- Diagnóstico Amplo de Tarefas no Banco ---")
    
    # 1. Total de tarefas ativas (PENDENTE/ATRASADO)
    total_ativas = conn.execute(text("SELECT count(*) FROM tarefas WHERE status IN ('PENDENTE', 'ATRASADO')")).scalar()
    print(f"Total de tarefas ativas (PENDENTE/ATRASADO): {total_ativas}")

    # 2. Verificar duplicações por (cliente_id, mes_ano, id_controle)
    q1 = conn.execute(text("""
        SELECT cliente_id, mes_ano, id_controle, count(*) 
        FROM tarefas 
        WHERE status IN ('PENDENTE', 'ATRASADO')
        GROUP BY cliente_id, mes_ano, id_controle 
        HAVING count(*) > 1
    """)).fetchall()
    print(f"Duplicados por (cliente, mes_ano, id_controle): {len(q1)}")

    # 3. Verificar duplicações por (cliente_id, mes_ano, obrigacao_id)
    q2 = conn.execute(text("""
        SELECT cliente_id, mes_ano, obrigacao_id, count(*) 
        FROM tarefas 
        WHERE status IN ('PENDENTE', 'ATRASADO')
        GROUP BY cliente_id, mes_ano, obrigacao_id 
        HAVING count(*) > 1
    """)).fetchall()
    print(f"Duplicados por (cliente, mes_ano, obrigacao_id): {len(q2)}")

    # 4. Verificar se existem tarefas pendentes sem obrigacao_id ou sem cliente_id
    q3 = conn.execute(text("""
        SELECT count(*) FROM tarefas WHERE obrigacao_id IS NULL OR cliente_id IS NULL
    """)).scalar()
    print(f"Tarefas sem cliente_id ou obrigacao_id: {q3}")
