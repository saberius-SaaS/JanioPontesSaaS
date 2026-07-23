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
    cur.execute("""
        SELECT schemaname, tablename, rowsecurity 
        FROM pg_tables 
        WHERE tablename IN ('clientes', 'tentativas_login', 'protocolos', 'tarefas')
    """)
    for r in cur.fetchall():
        print(f"Tabela: {r[1]} | RLS Ativo: {r[2]}")
        
    print("\n--- Políticas de RLS ---")
    cur.execute("""
        SELECT tablename, policyname, cmd, qual, with_check 
        FROM pg_policies 
        WHERE tablename IN ('clientes', 'tentativas_login', 'protocolos', 'tarefas')
    """)
    for r in cur.fetchall():
        print(f"Tabela: {r[0]} | Política: {r[1]} | Cmd: {r[2]} | Qual: {r[3]} | With Check: {r[4]}")
except Exception as e:
    print(f"Erro: {e}")
finally:
    conn.close()
