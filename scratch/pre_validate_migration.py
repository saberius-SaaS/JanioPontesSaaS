import sys
from sqlalchemy import text
from app.database import SessionLocal

TABELAS = [
    "tarefas",
    "protocolos",
    "historico_tarefas",
    "solicitacoes",
    "balancetes_analise",
    "sessoes_chat_cfo"
]

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    # 1. Obter todos os clientes cadastrados (normalizados)
    clientes_cadastrados = {
        row[0].strip().upper() for row in db.execute(text("SELECT cliente FROM clientes")).fetchall() if row[0]
    }
    print(f"Total de clientes cadastrados: {len(clientes_cadastrados)}\n")
    
    any_orphans = False
    
    for tabela in TABELAS:
        # Verificar se a tabela existe no banco
        existe = db.execute(text(
            "SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = :tabela)"
        ), {"tabela": tabela}).scalar()
        
        if not existe:
            print(f"Tabela '{tabela}' nao existe no banco. Pulando...")
            continue
            
        # Buscar clientes na tabela
        clientes_tabela = db.execute(text(f"SELECT DISTINCT cliente FROM {tabela}")).fetchall()
        
        orphans = []
        for row in clientes_tabela:
            nome = row[0]
            if nome:
                nome_norm = nome.strip().upper()
                if nome_norm not in clientes_cadastrados:
                    orphans.append(nome)
        
        if orphans:
            any_orphans = True
            print(f"ATENCAO Tabela '{tabela}': Encontrados {len(orphans)} nomes orfaos:")
            for o in orphans:
                print(f"   - '{o}'")
        else:
            print(f"OK Tabela '{tabela}': 0 nomes orfaos encontrados.")
            
    if not any_orphans:
        print("\n Tudo limpo! Nenhum nome orfao encontrado no banco de dados.")
    else:
        print("\n ATENCAO: Corrija os nomes orfaos acima antes de prosseguir com a migracao.")
        
except Exception as e:
    print(f"Erro na execucao: {e}")
finally:
    db.close()
