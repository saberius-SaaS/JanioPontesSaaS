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
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        
        tasks = db.query(models.Tarefa).filter(models.Tarefa.obrigacao_id == None).all()
        print(f"Total tasks to match: {len(tasks)}")
        
        unmatched = 0
        for t in tasks:
            # 1. Tentar busca exata por nome no mesmo tenant
            ob = db.query(models.Obrigacao).filter(
                models.Obrigacao.tenant_id == t.tenant_id,
                models.Obrigacao.nome == t.obrigacao
            ).first()
            
            # 2. Se não encontrar, tentar achar pelo prefixo (ex: "DAS_SIMPLES")
            if not ob:
                prefix = t.obrigacao.split(" ")[0].split("-")[0].strip()
                # Achar obrigacao no mesmo tenant que comece com o prefixo
                ob = db.query(models.Obrigacao).filter(
                    models.Obrigacao.tenant_id == t.tenant_id,
                    models.Obrigacao.nome.like(f"{prefix}%")
                ).first()
                
            if ob:
                print(f"MATCH: '{t.obrigacao}' -> Obrigacao ID: {ob.id} ('{ob.nome}')")
            else:
                print(f"MISSING MATCH: '{t.obrigacao}' (Prefix: '{prefix}')")
                unmatched += 1
                
        print(f"Unmatched count: {unmatched}")
            
    except Exception as e:
        print(f"Error checking DB: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    main()
