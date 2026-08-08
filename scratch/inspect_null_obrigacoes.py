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
        
        print("Listing tasks with null obrigacao_id:")
        tasks = db.query(models.Tarefa).filter(models.Tarefa.obrigacao_id == None).all()
        for t in tasks:
            print(f"ID: {t.id} | obrigacao (text): {t.obrigacao} | tenant_id: {t.tenant_id}")
            
    except Exception as e:
        print(f"Error checking DB: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    main()
