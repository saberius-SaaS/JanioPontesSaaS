"""Diagnóstico corrigido: encontrar tarefas, protocolos, histórico e regras com acao = 'ENVIR'."""
from sqlalchemy import text
from app.database import SessionLocal

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

# 1. Tarefas com acao ENVIR
print("=" * 60)
print("TAREFAS com acao = 'ENVIR'")
print("=" * 60)
rows = db.execute(text(
    "SELECT id, cliente, obrigacao, mes_ano, acao, status "
    "FROM tarefas WHERE acao = 'ENVIR' ORDER BY mes_ano, cliente"
)).fetchall()
print(f"Total: {len(rows)}")
for r in rows:
    print(f"  ID={r[0]} | {r[1]} | {r[2]} | {r[3]} | acao={r[4]} | status={r[5]}")

# 2. Protocolos com acao ENVIR
print("\n" + "=" * 60)
print("PROTOCOLOS com acao = 'ENVIR'")
print("=" * 60)
rows2 = db.execute(text(
    "SELECT id, cliente, obrigacao, protocolo, acao "
    "FROM protocolos WHERE acao = 'ENVIR' ORDER BY cliente"
)).fetchall()
print(f"Total: {len(rows2)}")
for r in rows2:
    print(f"  ID={r[0]} | {r[1]} | {r[2]} | {r[3]} | acao={r[4]}")

# 3. Histórico com acao ENVIR
print("\n" + "=" * 60)
print("HISTORICO_TAREFAS com acao = 'ENVIR'")
print("=" * 60)
rows3 = db.execute(text(
    "SELECT id, cliente, obrigacao, mes_ano, acao "
    "FROM historico_tarefas WHERE acao = 'ENVIR' ORDER BY mes_ano, cliente"
)).fetchall()
print(f"Total: {len(rows3)}")
for r in rows3:
    print(f"  ID={r[0]} | {r[1]} | {r[2]} | {r[3]} | acao={r[4]}")

# 4. Regras com acao ENVIR (causa raiz)
print("\n" + "=" * 60)
print("REGRAS com acao = 'ENVIR' (CAUSA RAIZ)")
print("=" * 60)
rows4 = db.execute(text(
    "SELECT id, obrigacao, acao, regime, grupo_regra, status "
    "FROM regras_obrigacoes WHERE acao = 'ENVIR' ORDER BY obrigacao"
)).fetchall()
print(f"Total: {len(rows4)}")
for r in rows4:
    print(f"  ID={r[0]} | {r[1]} | acao={r[2]} | regime={r[3]} | grupo={r[4]} | status={r[5]}")

db.close()
