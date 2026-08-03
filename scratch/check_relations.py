import os
import sys
from sqlalchemy import create_engine, text

# Setup database session
DATABASE_URL = "postgresql://app_user:AppUser%40%402026@35.196.169.166:5432/postgres"
engine = create_engine(DATABASE_URL)

with engine.connect() as conn:
    # Query with bypass RLS
    conn.execute(text("SET app.bypass_rls = 'on';"))
    
    # 1. Obter todas as regras recorrentes do dia 1
    regras = conn.execute(text("""
        SELECT id, cliente_id, cliente_nome, dia_geracao, titulo_template, ativo 
        FROM solicitacoes_recorrentes 
        WHERE dia_geracao = 1 AND ativo = true
    """)).fetchall()
    
    print(f"--- Encontradas {len(regras)} regras ativas para o dia 1 ---")
    for r in regras:
        print(f"Regra ID: {r.id} | Cliente Nome: {r.cliente_nome} | Cliente ID (na regra): {r.cliente_id} | Ativo: {r.ativo}")
        
        # Verificar se esse cliente_id existe na tabela clientes
        cli = conn.execute(text("SELECT id, cliente, status FROM clientes WHERE id = :cid"), {"cid": r.cliente_id}).fetchone()
        if cli:
            print(f"   => Cliente Encontrado: {cli.cliente} (ID: {cli.id}) | Status: {cli.status}")
        else:
            print(f"   => ❌ Cliente ID {r.cliente_id} NÃO EXISTE na tabela clientes!")
            
            # Buscar por similaridade de nome
            similares = conn.execute(text("SELECT id, cliente, status FROM clientes WHERE cliente ILIKE :nome"), {"nome": f"%{r.cliente_nome}%"}).fetchall()
            for s in similares:
                print(f"      -> Sugestão por Nome: {s.cliente} (ID: {s.id}) | Status: {s.status}")
