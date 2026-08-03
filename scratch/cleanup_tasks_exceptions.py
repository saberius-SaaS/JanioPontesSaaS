from sqlalchemy import text
from app.database import SessionLocal
from app.models import Cliente, Tarefa

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

try:
    print("--- 1. LIMPANDO EXCEÇÕES DOS CLIENTES ---")
    # Limpa exceções de todos os clientes
    clientes_com_excecoes = db.query(Cliente).filter(Cliente.excecoes != None, Cliente.excecoes != "").all()
    print(f"Encontrados {len(clientes_com_excecoes)} clientes com exceções para limpar.")
    for c in clientes_com_excecoes:
        print(f"  Limpando exceções de: {c.cliente} (Valor antigo: {c.excecoes})")
        c.excecoes = None
    
    print("\n--- 2. LIMPANDO TAREFAS DUPLICADAS (MES_ANO: 08/2026) ---")
    # Busca todas as tarefas do mês de 08/2026
    tarefas_08_2026 = db.query(Tarefa).filter(Tarefa.mes_ano == "08/2026").all()
    
    # Agrupa tarefas por (cliente, obrigacao) para identificar duplicados
    grouped = {}
    for t in tarefas_08_2026:
        key = (t.cliente.strip().upper(), t.obrigacao.strip().upper())
        if key not in grouped:
            grouped[key] = []
        grouped[key].append(t)
        
    deletadas = 0
    for key, ts in grouped.items():
        if len(ts) > 1:
            print(f"Duplicados encontrados para {key[0]} - {key[1]}:")
            # Queremos manter a que possui cliente_id preenchido.
            # Se houver mais de uma, mantemos a mais recente ou a com ID e deletamos as outras.
            ts_sorted = sorted(ts, key=lambda x: (x.cliente_id is not None, x.vencimento), reverse=True)
            manter = ts_sorted[0]
            remover = ts_sorted[1:]
            print(f"  Manter: ID={manter.id} | ClienteID={manter.cliente_id} | Status={manter.status}")
            for r in remover:
                print(f"  Remover: ID={r.id} | ClienteID={r.cliente_id} | Status={r.status}")
                db.delete(r)
                deletadas += 1
                
    db.commit()
    print(f"\nSucesso! {deletadas} tarefas duplicadas foram removidas.")
except Exception as e:
    db.rollback()
    print("Erro durante a execução do cleanup:", e)
finally:
    db.close()
