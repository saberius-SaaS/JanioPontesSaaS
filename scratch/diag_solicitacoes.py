"""Diagnóstico: verifica dados das solicitações recorrentes e solicitações geradas."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from urllib.parse import quote_plus
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

DB_USER = "app_user"
DB_PASSWORD = quote_plus("AppUser@@2026")
DB_NAME = "postgres"
DB_HOST = "35.196.169.166"
DB_PORT = "5432"

url = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(url)
Session = sessionmaker(bind=engine)
db = Session()

db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

print("=" * 80)
print("1) REGRAS DE SOLICITAÇÕES RECORRENTES (tabela solicitacoes_recorrentes)")
print("=" * 80)
rows = db.execute(text("""
    SELECT id, cliente_nome, departamento, responsavel, email_override,
           titulo_template, dia_geracao, ativo
    FROM solicitacoes_recorrentes
    ORDER BY cliente_nome
""")).fetchall()

if not rows:
    print("  >>> NENHUMA regra cadastrada!")
else:
    for r in rows:
        print(f"  Cliente: {r.cliente_nome}")
        print(f"    Departamento: {r.departamento} | Responsável: {r.responsavel}")
        print(f"    Email Override: {r.email_override or '(nenhum)'}")
        print(f"    Template: {r.titulo_template}")
        print(f"    Dia Geração: {r.dia_geracao} | Ativo: {r.ativo}")
        print()

print("=" * 80)
print("2) ÚLTIMAS 20 SOLICITAÇÕES GERADAS (tabela solicitacoes)")
print("=" * 80)
solic = db.execute(text("""
    SELECT id_legado, data, cliente, email, pedido, status, responsavel
    FROM solicitacoes
    ORDER BY data DESC
    LIMIT 20
""")).fetchall()

if not solic:
    print("  >>> NENHUMA solicitação encontrada!")
else:
    for s in solic:
        print(f"  [{s.status}] {s.id_legado} | {s.data}")
        print(f"    Cliente: {s.cliente} | Email: {s.email}")
        print(f"    Responsável: {s.responsavel}")
        print(f"    Pedido: {(s.pedido or '')[:100]}...")
        print()

print("=" * 80)
print("3) USUÁRIOS E SEUS EMAILS (para cruzar com responsavel)")
print("=" * 80)
users = db.execute(text("""
    SELECT nome, email FROM usuarios WHERE ativo = true ORDER BY nome
""")).fetchall()

for u in users:
    print(f"  {u.nome} → {u.email}")

db.close()
