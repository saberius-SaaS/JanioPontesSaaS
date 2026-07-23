import os
import psycopg2
from dotenv import load_dotenv
load_dotenv()

conn = psycopg2.connect(
    dbname=os.getenv('DB_NAME'), user=os.getenv('DB_USER'),
    password=os.getenv('DB_PASSWORD'), host=os.getenv('DB_HOST'),
    port=os.getenv('DB_PORT', '5432')
)
cur = conn.cursor()

try:
    print("--- Tentando simular sem bypass_rls = 'on' ---")
    try:
        cur.execute("SELECT count(*) FROM tentativas_login")
        count = cur.fetchone()[0]
        print(f"Sucesso na contagem: {count}")
    except Exception as e:
        print(f"Erro sem bypass_rls: {e}")
        conn.rollback()

    print("--- Tentando com bypass_rls = 'on' ---")
    cur.execute("SET LOCAL app.bypass_rls = 'on'")
    cur.execute("SELECT count(*) FROM tentativas_login")
    count = cur.fetchone()[0]
    print(f"Sucesso com bypass_rls: {count}")

    print("--- Tentando query de Clientes ATIVOS ---")
    cur.execute("SELECT count(*) FROM clientes WHERE status = 'ATIVO'")
    count_cli = cur.fetchone()[0]
    print(f"Clientes ativos: {count_cli}")

except Exception as e:
    print(f"Erro geral: {e}")
finally:
    conn.close()
