import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from sqlalchemy import text
from app.database import SessionLocal
from app.models.tarefa import Tarefa

def main():
    db = SessionLocal()
    db.info["bypass_rls"] = True
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    # Busca todas as tarefas
    todas = db.query(Tarefa).all()
    
    vistos = set()
    para_deletar = []
    
    for t in todas:
        chave = (t.tenant_id, t.mes_ano, t.cliente, t.obrigacao)
        if chave in vistos:
            para_deletar.append(t)
        else:
            vistos.add(chave)
            
    print(f"Total de tarefas a deletar (duplicadas): {len(para_deletar)}")
    
    for t in para_deletar:
        db.delete(t)
        
    db.commit()
    print("Limpeza concluída com sucesso.")
    db.close()

if __name__ == '__main__':
    main()
