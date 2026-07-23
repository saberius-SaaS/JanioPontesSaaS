"""Re-run backfill for cliente_id with explicit RLS bypass."""
from sqlalchemy import text
from app.database import SessionLocal

TABLES = ["tarefas", "protocolos", "historico_tarefas", "solicitacoes", "balancetes_analise", "sessoes_chat_cfo"]

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    for table in TABLES:
        sql = text(f"""
            UPDATE {table} t
            SET cliente_id = c.id
            FROM clientes c
            WHERE t.cliente = c.cliente
              AND t.tenant_id = c.tenant_id
              AND t.cliente_id IS NULL
        """)
        result = db.execute(sql)
        print(f"{table}: {result.rowcount} registros atualizados")
    
    db.commit()
    print("\n✅ Backfill completo!")
    
    # Verificação pós-backfill
    print("\n--- Verificação ---")
    for table in TABLES:
        total = db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
        filled = db.execute(text(f"SELECT COUNT(*) FROM {table} WHERE cliente_id IS NOT NULL")).scalar()
        null = db.execute(text(f"SELECT COUNT(*) FROM {table} WHERE cliente_id IS NULL")).scalar()
        print(f"{table}: {filled}/{total} preenchidos, {null} NULL restantes")

except Exception as e:
    db.rollback()
    print(f"❌ Erro: {e}")
finally:
    db.close()
