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
    print("=== AMOSTRA DE TAREFAS NA TABELA TAREFAS ===")
    
    cnt = conn.execute(text("SELECT count(*) FROM tarefas")).scalar()
    print(f"Total de registros na tabela tarefas: {cnt}")
    
    tarefas = conn.execute(text("""
        SELECT t.id, t.mes_ano, t.obrigacao_id, c.cliente, t.vencimento, t.id_controle
        FROM tarefas t
        LEFT JOIN clientes c ON c.id = t.cliente_id
        LIMIT 20
    """)).fetchall()
    
    for t in tarefas:
        print(t)

    print("\n=== AMOSTRA DE CLIENTES ===")
    clientes = conn.execute(text("SELECT id, cliente FROM clientes LIMIT 10")).fetchall()
    for c in clientes:
        print(c)
