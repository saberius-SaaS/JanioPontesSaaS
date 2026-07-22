"""Patch: propagar renomeacao do cliente nas tabelas relacionadas."""
from sqlalchemy import text
from app.database import SessionLocal

NOME_ANTIGO = "JANIO PONTES CONTABILIDADE LTDA"
NOME_NOVO = "JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA"

TABELAS = [
    "tarefas",
    "protocolos",
    "historico_tarefas",
    "solicitacoes",
]

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    for tabela in TABELAS:
        r = db.execute(
            text(f"UPDATE {tabela} SET cliente = :novo WHERE cliente = :antigo"),
            {"novo": NOME_NOVO, "antigo": NOME_ANTIGO},
        )
        print(f"{tabela}: {r.rowcount} registros atualizados")
    db.commit()
    print("\nPatch concluido com sucesso.")
except Exception as e:
    db.rollback()
    print(f"\nErro: {e}")
finally:
    db.close()
