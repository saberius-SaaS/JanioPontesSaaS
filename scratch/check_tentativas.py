import os, psycopg2
from dotenv import load_dotenv
load_dotenv()

conn = psycopg2.connect(
    dbname=os.getenv('DB_NAME'), user=os.getenv('DB_USER'),
    password=os.getenv('DB_PASSWORD'), host=os.getenv('DB_HOST'),
    port=os.getenv('DB_PORT', '5432')
)
cur = conn.cursor()

try:
    cur.execute("SET LOCAL app.bypass_rls = 'on'")
    cur.execute("SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'tentativas_login')")
    exists = cur.fetchone()[0]
    print(f"Tabela 'tentativas_login' existe: {exists}")
    
    if exists:
        cur.execute("SELECT count(*) FROM tentativas_login")
        count = cur.fetchone()[0]
        print(f"Quantidade de registros: {count}")
except Exception as e:
    print(f"Erro ao verificar tabela: {e}")
finally:
    conn.close()
