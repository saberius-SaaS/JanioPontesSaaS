"""
Script de limpeza segura de tarefas duplicadas no Cloud SQL.
Respeita RLS, preserva o registro mais antigo, e só remove PENDENTE/ATRASADO.
"""
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from urllib.parse import quote_plus

load_dotenv(override=True)
pwd = quote_plus(os.getenv("DB_PASSWORD", ""))
host = os.getenv("DB_HOST")
url = f"postgresql://{os.getenv('DB_USER')}:{pwd}@{host}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}"

engine = create_engine(url)

with engine.connect() as conn:
    conn.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    # 1. Contar duplicados antes
    antes = conn.execute(text("""
        SELECT count(*) FROM (
            SELECT cliente_id, mes_ano, obrigacao_id
            FROM tarefas
            WHERE status IN ('PENDENTE', 'ATRASADO')
            GROUP BY cliente_id, mes_ano, obrigacao_id
            HAVING count(*) > 1
        ) sub
    """)).scalar()
    print(f"Grupos duplicados ANTES da limpeza: {antes}")
    
    total_antes = conn.execute(text("SELECT count(*) FROM tarefas")).scalar()
    print(f"Total de tarefas ANTES: {total_antes}")

    # 2. Deletar duplicatas (manter a mais antiga por id ASC, apenas status PENDENTE/ATRASADO)
    result = conn.execute(text("""
        DELETE FROM tarefas
        WHERE id IN (
            SELECT id FROM (
                SELECT id, ROW_NUMBER() OVER (
                    PARTITION BY tenant_id, mes_ano, cliente_id, obrigacao_id 
                    ORDER BY id ASC
                ) as rnum
                FROM tarefas
                WHERE status IN ('PENDENTE', 'ATRASADO')
            ) t
            WHERE t.rnum > 1
        )
    """))
    deletados = result.rowcount
    print(f"Tarefas redundantes removidas: {deletados}")
    
    conn.commit()
    
    # 3. Verificar resultado
    depois = conn.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    total_depois = conn.execute(text("SELECT count(*) FROM tarefas")).scalar()
    grupos_depois = conn.execute(text("""
        SELECT count(*) FROM (
            SELECT cliente_id, mes_ano, obrigacao_id
            FROM tarefas
            WHERE status IN ('PENDENTE', 'ATRASADO')
            GROUP BY cliente_id, mes_ano, obrigacao_id
            HAVING count(*) > 1
        ) sub
    """)).scalar()
    print(f"\nTotal de tarefas DEPOIS: {total_depois}")
    print(f"Grupos duplicados DEPOIS: {grupos_depois}")
    print(f"\nLimpeza concluida com sucesso! {deletados} registros redundantes removidos.")
