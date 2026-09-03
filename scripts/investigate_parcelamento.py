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
    print("=== BUSCA POR 'PARCELAMENTO' NA TABELA DE TAREFAS ===")
    
    tarefas = conn.execute(text("""
        SELECT t.id, t.mes_ano, t.obrigacao_id, o.nome, t.vencimento, c.cliente, t.id_controle
        FROM tarefas t
        LEFT JOIN clientes c ON c.id = t.cliente_id
        LEFT JOIN obrigacoes o ON o.id = t.obrigacao_id
        WHERE o.nome ILIKE '%PARCELAMENTO%' OR t.id_controle ILIKE '%PARCELAMENTO%'
    """)).fetchall()
    
    print(f"Tarefas de Parcelamento encontradas: {len(tarefas)}")
    for t in tarefas:
        print(f"ID: {t[0]} | Cliente: {t[5]} | Obrigação: {t[3]} | Vencto: {t[4]} | Ctrl: {t[6]}")

    print("\n=== REGRAS DE PARCELAMENTO ===")
    regras = conn.execute(text("SELECT id, obrigacao, obrigacao_id, grupo_regra, departamento FROM regras_obrigacoes WHERE obrigacao ILIKE '%PARCELAMENTO%'")).fetchall()
    for r in regras:
        print(f"Regra ID: {r[0]} | Obrigação: {r[1]} | ObrigID: {r[2]} | Grupo: {r[3]} | Depto: {r[4]}")
