import sys
import os
from sqlalchemy import text
from sqlalchemy.orm import Session

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import SessionLocal
from app import models

def main():
    db: Session = SessionLocal()
    try:
        # Injetar bypass RLS conforme regras de segurança do sistema
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        
        tasks = db.query(models.Tarefa).filter(models.Tarefa.obrigacao_id == None).all()
        print(f"Total tasks to backfill: {len(tasks)}")
        
        updated_count = 0
        for t in tasks:
            # 1. Tentar busca exata por nome no mesmo tenant
            ob = db.query(models.Obrigacao).filter(
                models.Obrigacao.tenant_id == t.tenant_id,
                models.Obrigacao.nome == t.obrigacao
            ).first()
            
            # 2. Se não encontrar, tentar achar pelo prefixo (ex: "DAS_SIMPLES")
            if not ob:
                prefix = t.obrigacao.split(" ")[0].split("-")[0].strip()
                ob = db.query(models.Obrigacao).filter(
                    models.Obrigacao.tenant_id == t.tenant_id,
                    models.Obrigacao.nome.like(f"{prefix}%")
                ).first()
                
            if ob:
                t.obrigacao_id = ob.id
                updated_count += 1
                print(f"Updated Task {t.id}: '{t.obrigacao}' -> Obrigacao ID: {ob.id} ('{ob.nome}')")
            else:
                print(f"WARNING: Could not find match for '{t.obrigacao}' (Prefix: '{prefix}')")
        
        if updated_count > 0:
            db.commit()
            print(f"Successfully committed backfill for {updated_count} tasks.")
        else:
            print("No tasks updated.")
            
    except Exception as e:
        db.rollback()
        print(f"Error executing backfill: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    main()
