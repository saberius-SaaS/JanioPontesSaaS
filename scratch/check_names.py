from sqlalchemy import text
from app.database import SessionLocal

orphans = [
    "ARTHUR TIVERON",
    "DAVID LOPES",
    "NATHAN REZENDE SILVA",
    "SUPERMERCADO PADROEIRA LTDA",
    "CECILIO DEC. E INTERIORES LTDA",
    "JANIO PONTES CONTABILIDADE, SOLU"
]

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    print("--- Buscando correspondencias semelhantes em CLIENTES ---")
    
    # 1. Verificar o caso Janio Pontes Contabilidade
    res_janio = db.execute(text("SELECT id, cliente FROM clientes WHERE cliente ILIKE '%JANIO PONTES%'")).fetchall()
    print("Janio Pontes in CLIENTES:")
    for r in res_janio:
        print(f"  ID: {r[0]} | Cliente: {r[1]!r}")
        
    for o in orphans[:-1]:
        # Buscar algo similar
        term = f"%{o.split()[0]}%"
        res = db.execute(text("SELECT id, cliente FROM clientes WHERE cliente ILIKE :term"), {"term": term}).fetchall()
        print(f"\nBusca por: '{o}' (termo: '{term}'):")
        if res:
            for r in res:
                print(f"  Encontrado -> ID: {r[0]} | Cliente: {r[1]!r}")
        else:
            print("  Nenhuma correspondencia encontrada.")
            
except Exception as e:
    print(f"Erro: {e}")
finally:
    db.close()
