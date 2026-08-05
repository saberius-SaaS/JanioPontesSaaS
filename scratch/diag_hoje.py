"""Verifica se solicitações foram geradas hoje (05/08/2026)."""
import sys, os, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
from urllib.parse import quote_plus
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

url = f"postgresql://app_user:{quote_plus('AppUser@@2026')}@35.196.169.166:5432/postgres"
db = sessionmaker(bind=create_engine(url))()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

print("=== Solicitacoes de HOJE (2026-08-05) ===")
rows = db.execute(text("""
    SELECT id_legado, data, cliente, email, status, responsavel, pedido
    FROM solicitacoes
    WHERE data::date = '2026-08-05'
    ORDER BY data DESC
""")).fetchall()

if not rows:
    print("  >>> NENHUMA solicitacao gerada hoje!")
else:
    for r in rows:
        print(f"  {r.id_legado} | {r.data} | {r.cliente} | {r.status}")

print(f"\nTotal: {len(rows)}")

print("\n=== Regras ativas com dia_geracao = 5 ===")
regras = db.execute(text("""
    SELECT cliente_nome, dia_geracao, titulo_template, ativo
    FROM solicitacoes_recorrentes
    WHERE dia_geracao = 5 AND ativo = true
""")).fetchall()

if not regras:
    print("  >>> NENHUMA regra com dia_geracao=5!")
else:
    for r in regras:
        print(f"  {r.cliente_nome} | dia={r.dia_geracao} | {r.titulo_template}")

print(f"\nTotal regras dia 5: {len(regras)}")

print("\n=== Todos os dia_geracao distintos das regras ativas ===")
dias = db.execute(text("""
    SELECT DISTINCT dia_geracao FROM solicitacoes_recorrentes WHERE ativo = true ORDER BY dia_geracao
""")).fetchall()
print(f"  Dias configurados: {[d[0] for d in dias]}")

db.close()
