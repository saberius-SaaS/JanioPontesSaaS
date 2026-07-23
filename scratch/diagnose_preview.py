from sqlalchemy import text
from app.database import SessionLocal

CLIENT_ID = "50b1f635-c7e7-44c4-ace1-4967e151b684"

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    # 1. Buscar o cliente
    r = db.execute(text("SELECT id, cliente FROM clientes WHERE id = :cid"), {"cid": CLIENT_ID}).first()
    if r:
        print(f"Cliente encontrado: {r[1]!r} (ID: {r[0]})")
    else:
        print("Cliente NAO encontrado!")
        
    nome = r[1] if r else None
    
    # 2. Protocolos com cliente_id preenchido vs NULL
    total_by_name = db.execute(text("SELECT COUNT(*) FROM protocolos WHERE cliente = :n"), {"n": nome}).scalar()
    total_by_id = db.execute(text("SELECT COUNT(*) FROM protocolos WHERE cliente_id = :cid"), {"cid": CLIENT_ID}).scalar()
    total_null = db.execute(text("SELECT COUNT(*) FROM protocolos WHERE cliente = :n AND cliente_id IS NULL"), {"n": nome}).scalar()
    print(f"\nProtocolos: {total_by_name} por nome | {total_by_id} por ID | {total_null} com cliente_id NULL")
    
    # 3. Balancetes
    total_bal_name = db.execute(text("SELECT COUNT(*) FROM balancetes_analise WHERE cliente = :n"), {"n": nome}).scalar()
    total_bal_id = db.execute(text("SELECT COUNT(*) FROM balancetes_analise WHERE cliente_id = :cid"), {"cid": CLIENT_ID}).scalar()
    total_bal_null = db.execute(text("SELECT COUNT(*) FROM balancetes_analise WHERE cliente = :n AND cliente_id IS NULL"), {"n": nome}).scalar()
    print(f"Balancetes: {total_bal_name} por nome | {total_bal_id} por ID | {total_bal_null} com cliente_id NULL")
    
    # 4. Tarefas
    total_tar_name = db.execute(text("SELECT COUNT(*) FROM tarefas WHERE cliente = :n"), {"n": nome}).scalar()
    total_tar_id = db.execute(text("SELECT COUNT(*) FROM tarefas WHERE cliente_id = :cid"), {"cid": CLIENT_ID}).scalar()
    total_tar_null = db.execute(text("SELECT COUNT(*) FROM tarefas WHERE cliente = :n AND cliente_id IS NULL"), {"n": nome}).scalar()
    print(f"Tarefas:    {total_tar_name} por nome | {total_tar_id} por ID | {total_tar_null} com cliente_id NULL")
    
    # 5. Historico
    total_hist_name = db.execute(text("SELECT COUNT(*) FROM historico_tarefas WHERE cliente = :n"), {"n": nome}).scalar()
    total_hist_id = db.execute(text("SELECT COUNT(*) FROM historico_tarefas WHERE cliente_id = :cid"), {"cid": CLIENT_ID}).scalar()
    total_hist_null = db.execute(text("SELECT COUNT(*) FROM historico_tarefas WHERE cliente = :n AND cliente_id IS NULL"), {"n": nome}).scalar()
    print(f"Historico:  {total_hist_name} por nome | {total_hist_id} por ID | {total_hist_null} com cliente_id NULL")

    # 6. Solicitacoes
    total_sol_name = db.execute(text("SELECT COUNT(*) FROM solicitacoes WHERE cliente = :n"), {"n": nome}).scalar()
    total_sol_id = db.execute(text("SELECT COUNT(*) FROM solicitacoes WHERE cliente_id = :cid"), {"cid": CLIENT_ID}).scalar()
    print(f"Solicit.:   {total_sol_name} por nome | {total_sol_id} por ID")

except Exception as e:
    print(f"Erro: {e}")
finally:
    db.close()
