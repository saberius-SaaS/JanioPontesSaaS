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
    print("=== BUSCA POR 'LDC ESPACOS INTEGRADOS LTDA' OU 'LDC' ===")
    
    # 1. Buscar cliente
    cli = conn.execute(text("SELECT id, cliente FROM clientes WHERE cliente ILIKE '%LDC%'")).fetchall()
    print("Clientes encontrados:", cli)
    
    for c in cli:
        c_id, c_nome = c
        print(f"\n--- Tarefas do cliente: {c_nome} (ID: {c_id}) ---")
        
        tarefas = conn.execute(text("""
            SELECT id, mes_ano, obrigacao_id, departamento, responsavel, status, id_controle, vencimento, acao
            FROM tarefas 
            WHERE cliente_id = :cid
            ORDER BY vencimento ASC, id ASC
        """), {"cid": c_id}).fetchall()
        
        for t in tarefas:
            obrig_nome = conn.execute(text("SELECT nome FROM obrigacoes WHERE id = :oid"), {"oid": t[2]}).scalar() if t[2] else "SEM_OBRIGACAO_ID"
            print(f"ID: {t[0]} | Mês: {t[1]} | ObrigID: {t[2]} ({obrig_nome}) | Vencto: {t[7]} | Resp: {t[4]} | Status: {t[5]} | Acao: {t[8]} | Ctrl: {t[6]}")

