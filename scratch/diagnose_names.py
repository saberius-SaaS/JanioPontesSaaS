from sqlalchemy import text
from app.database import SessionLocal

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    # Verificar nomes distintos nas tabelas filhas vs tabela principal
    nome_principal = db.execute(text("SELECT cliente FROM clientes WHERE id = '50b1f635-c7e7-44c4-ace1-4967e151b684'")).scalar()
    print(f"Nome em CLIENTES: {nome_principal!r} (len={len(nome_principal)})")
    print(f"Bytes: {nome_principal.encode('utf-8')!r}")
    
    nome_tarefa = db.execute(text("SELECT DISTINCT cliente FROM tarefas WHERE cliente ILIKE '%SINASEFE%' LIMIT 1")).scalar()
    if nome_tarefa:
        print(f"\nNome em TAREFAS:  {nome_tarefa!r} (len={len(nome_tarefa)})")
        print(f"Bytes: {nome_tarefa.encode('utf-8')!r}")
        print(f"Iguais? {nome_principal == nome_tarefa}")
        if nome_principal != nome_tarefa:
            for i, (a, b) in enumerate(zip(nome_principal, nome_tarefa)):
                if a != b:
                    print(f"  Diff at pos {i}: {a!r} (ord={ord(a)}) vs {b!r} (ord={ord(b)})")
    
    # Contar quantos clientes tem backfill NULL no total
    total_null = db.execute(text("SELECT COUNT(DISTINCT cliente) FROM protocolos WHERE cliente_id IS NULL")).scalar()
    print(f"\nTotal clientes distintos com protocolos sem ID: {total_null}")
    
    nomes_null = db.execute(text("SELECT DISTINCT cliente FROM protocolos WHERE cliente_id IS NULL ORDER BY cliente")).fetchall()
    for r in nomes_null:
        print(f"  - {r[0]!r}")
        
except Exception as e:
    print(f"Erro: {e}")
finally:
    db.close()
