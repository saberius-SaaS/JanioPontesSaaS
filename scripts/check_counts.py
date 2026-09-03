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
    print("=== INSPEÇÃO DE TODAS AS TABELAS QUE POSSUEM 'LDC' OU 'PARCELAMENTO' ===")
    
    # Buscar LDC em clientes
    cli = conn.execute(text("SELECT id, cliente FROM clientes WHERE cliente ILIKE '%LDC%'")).fetchall()
    print("Clientes com LDC:", cli)

    # Buscar LDC em tarefas (coluna texto ou json)
    tar_ldc = conn.execute(text("SELECT id, cliente_id, me_ano, vencimento FROM tarefas WHERE id_controle ILIKE '%LDC%'")).fetchall() if conn.execute(text("SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name='tarefas' AND column_name='me_ano')")).scalar() else []
    
    # Listar quantidade de registros em tarefas
    q_tarefas = conn.execute(text("SELECT count(*) FROM tarefas")).scalar()
    print("Count tarefas:", q_tarefas)

    # Listar quantidade de registros em obrigacoes
    q_obrig = conn.execute(text("SELECT count(*) FROM obrigacoes")).scalar()
    print("Count obrigacoes:", q_obrig)

    # Listar quantidade de clientes
    q_cli = conn.execute(text("SELECT count(*) FROM clientes")).scalar()
    print("Count clientes:", q_cli)
