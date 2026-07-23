from sqlalchemy import text
from app.database import SessionLocal

TABLES = ["tarefas", "protocolos", "historico_tarefas", "solicitacoes", "balancetes_analise", "sessoes_chat_cfo"]

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

    print("=== ESTADO ATUAL DE TODAS AS TABELAS ===\n")
    for table in TABLES:
        total = db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
        filled = db.execute(text(f"SELECT COUNT(*) FROM {table} WHERE cliente_id IS NOT NULL")).scalar()
        null_count = db.execute(text(f"SELECT COUNT(*) FROM {table} WHERE cliente_id IS NULL")).scalar()
        pct = (filled / total * 100) if total > 0 else 0
        print(f"{table:25s}: {filled:5d}/{total:5d} preenchidos ({pct:.1f}%) | {null_count} NULL")

    # Listar clientes orfaos restantes (com NULL)
    print("\n=== REGISTROS ORFAOS (cliente_id IS NULL) ===\n")
    has_orphans = False
    for table in TABLES:
        orphans = db.execute(text(f"""
            SELECT DISTINCT t.cliente 
            FROM {table} t 
            WHERE t.cliente_id IS NULL 
            ORDER BY t.cliente
        """)).fetchall()
        if orphans:
            has_orphans = True
            print(f"{table} ({len(orphans)} nomes distintos):")
            for r in orphans:
                # Verificar se existe na tabela clientes
                exists = db.execute(text("SELECT COUNT(*) FROM clientes WHERE cliente = :n"), {"n": r[0]}).scalar()
                status = "EXISTE em clientes" if exists else "NAO existe em clientes (deletado)"
                print(f"  - {r[0]!r} -> {status}")
            print()
    
    if not has_orphans:
        print("Nenhum registro orfao encontrado!")

except Exception as e:
    print(f"Erro: {e}")
finally:
    db.close()
