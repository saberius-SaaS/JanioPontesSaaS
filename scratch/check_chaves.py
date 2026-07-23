import os, psycopg2, json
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
    cur.execute("SELECT id, cliente, chaves_acesso FROM clientes WHERE chaves_acesso IS NOT NULL AND chaves_acesso != ''")
    rows = cur.fetchall()
    print(f"Total de clientes com chaves_acesso: {len(rows)}")
    for r in rows[:10]:
        print(f"ID: {r[0]} | Cliente: {r[1]}")
        print(f"  Chaves: {r[2]}")
        try:
            val = json.loads(r[2])
            print(f"  Tipo do parsed: {type(val)}")
        except Exception as e:
            print(f"  Erro ao parsear json: {e}")
        print("-" * 40)
except Exception as e:
    print(f"Erro ao verificar chaves: {e}")
finally:
    conn.close()
