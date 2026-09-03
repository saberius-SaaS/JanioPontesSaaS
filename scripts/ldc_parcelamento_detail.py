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
    conn.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    print("=== INSPEÇÃO DAS TAREFAS DE PARCELAMENTO DA LDC COM VENCIMENTO 18/09/2026 ===")
    tasks = conn.execute(text("""
        SELECT t.id, t.mes_ano, o.nome, t.vencimento, t.status, t.id_controle, t.obrigacao_id, t.departamento, t.responsavel, t.acao
        FROM tarefas t
        JOIN clientes c ON c.id = t.cliente_id
        LEFT JOIN obrigacoes o ON o.id = t.obrigacao_id
        WHERE c.cliente ILIKE '%LDC%' AND o.nome ILIKE '%PARCELAMENTO%' AND t.vencimento = '2026-09-18'
    """)).fetchall()
    
    for row in tasks:
        print(f"ID: {row[0]} | Mês: {row[1]} | Obrigação: {row[2]} | ObrigID: {row[6]} | Depto: {row[7]} | Resp: {row[8]} | Acao: {row[9]} | Status: {row[4]} | Ctrl: {row[5]}")

