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
    print("--- Verificando Tarefas Duplicadas no Banco ---")
    query_duplicados = text("""
        SELECT tenant_id, mes_ano, cliente_id, obrigacao_id, COUNT(*) as qtd
        FROM tarefas
        GROUP BY tenant_id, mes_ano, cliente_id, obrigacao_id
        HAVING COUNT(*) > 1;
    """)
    dups = conn.execute(query_duplicados).fetchall()
    print(f"Grupos duplicados encontrados: {len(dups)}")
    
    total_deletados = 0
    for d in dups:
        tenant_id, mes_ano, cliente_id, obrigacao_id, count = d
        print(f"Duplicado: Tenant={tenant_id}, Mês={mes_ano}, Cliente={cliente_id}, Obrigação={obrigacao_id} -> {count} registros")
        
        delete_sql = text("""
            DELETE FROM tarefas
            WHERE id IN (
                SELECT id FROM (
                    SELECT id, ROW_NUMBER() OVER (
                        PARTITION BY tenant_id, mes_ano, cliente_id, obrigacao_id 
                        ORDER BY id ASC
                    ) as rnum
                    FROM tarefas
                    WHERE tenant_id = :tenant_id 
                      AND mes_ano = :mes_ano 
                      AND cliente_id = :cliente_id 
                      AND obrigacao_id = :obrigacao_id
                ) t
                WHERE t.rnum > 1
            )
            AND status IN ('PENDENTE', 'ATRASADO');
        """)
        res = conn.execute(delete_sql, {
            "tenant_id": tenant_id,
            "mes_ano": mes_ano,
            "cliente_id": cliente_id,
            "obrigacao_id": obrigacao_id
        })
        total_deletados += res.rowcount
        
    conn.commit()
    print(f"\nConcluído! Total de tarefas redundantes limpas: {total_deletados}")
