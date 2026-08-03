"""
Backfill em lote (Bulk) usando SQL direto para associar obrigacao_id,
otimizando a performance para tabelas grandes como historico_tarefas.
"""
import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from sqlalchemy import text
from app.database import SessionLocal


def backfill_obrigacao_ids_bulk():
    db = SessionLocal()
    db.info["bypass_rls"] = True

    try:
        print("Iniciando transação em lote...", flush=True)
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

        # 1. regras_obrigacoes
        print("Atualizando regras_obrigacoes...", flush=True)
        r1 = db.execute(text("""
            UPDATE regras_obrigacoes
            SET obrigacao_id = o.id
            FROM obrigacoes o
            WHERE TRIM(regras_obrigacoes.obrigacao) = o.nome
              AND regras_obrigacoes.tenant_id = o.tenant_id
              AND regras_obrigacoes.obrigacao_id IS NULL;
        """))
        print(f"  regras_obrigacoes: {r1.rowcount} linhas atualizadas.", flush=True)

        # 2. tarefas
        print("Atualizando tarefas...", flush=True)
        r2 = db.execute(text("""
            UPDATE tarefas
            SET obrigacao_id = o.id
            FROM obrigacoes o
            WHERE TRIM(tarefas.obrigacao) = o.nome
              AND tarefas.tenant_id = o.tenant_id
              AND tarefas.obrigacao_id IS NULL;
        """))
        print(f"  tarefas: {r2.rowcount} linhas atualizadas.", flush=True)

        # 3. protocolos
        print("Atualizando protocolos...", flush=True)
        r3 = db.execute(text("""
            UPDATE protocolos
            SET obrigacao_id = o.id
            FROM obrigacoes o
            WHERE TRIM(protocolos.obrigacao) = o.nome
              AND protocolos.tenant_id = o.tenant_id
              AND protocolos.obrigacao_id IS NULL;
        """))
        print(f"  protocolos: {r3.rowcount} linhas atualizadas.", flush=True)

        # 4. historico_tarefas
        print("Atualizando historico_tarefas...", flush=True)
        r4 = db.execute(text("""
            UPDATE historico_tarefas
            SET obrigacao_id = o.id
            FROM obrigacoes o
            WHERE TRIM(historico_tarefas.obrigacao) = o.nome
              AND historico_tarefas.tenant_id = o.tenant_id
              AND historico_tarefas.obrigacao_id IS NULL;
        """))
        print(f"  historico_tarefas: {r4.rowcount} linhas atualizadas.", flush=True)

        # 5. workflows (fase_atual_id)
        print("Atualizando workflows (fase_atual_id)...", flush=True)
        r5 = db.execute(text("""
            UPDATE workflows
            SET fase_atual_id = o.id
            FROM obrigacoes o
            WHERE TRIM(workflows.fase_atual) = o.nome
              AND workflows.tenant_id = o.tenant_id
              AND workflows.fase_atual_id IS NULL;
        """))
        print(f"  workflows (fase_atual): {r5.rowcount} linhas atualizadas.", flush=True)

        # 6. workflows (proxima_fase_id)
        print("Atualizando workflows (proxima_fase_id)...", flush=True)
        r6 = db.execute(text("""
            UPDATE workflows
            SET proxima_fase_id = o.id
            FROM obrigacoes o
            WHERE TRIM(workflows.proxima_fase) = o.nome
              AND workflows.tenant_id = o.tenant_id
              AND workflows.proxima_fase_id IS NULL;
        """))
        print(f"  workflows (proxima_fase): {r6.rowcount} linhas atualizadas.", flush=True)

        db.commit()
        print("\nBackfill em lote concluído com sucesso!", flush=True)

    except Exception as e:
        db.rollback()
        print(f"Erro durante backfill em lote: {e}", flush=True)
        raise e
    finally:
        db.close()


if __name__ == "__main__":
    backfill_obrigacao_ids_bulk()
