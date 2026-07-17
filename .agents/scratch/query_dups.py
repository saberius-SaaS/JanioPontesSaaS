import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from sqlalchemy import func, text
from app.database import SessionLocal
from app.models.tarefa import Tarefa

def main():
    db = SessionLocal()
    # Pela database.py, definir na info permite que o event listener aplique no after_begin
    db.info["bypass_rls"] = True
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    dups = db.query(
        Tarefa.mes_ano, Tarefa.cliente, Tarefa.obrigacao, func.count(Tarefa.id).label('qtd')
    ).group_by(
        Tarefa.mes_ano, Tarefa.cliente, Tarefa.obrigacao
    ).having(
        func.count(Tarefa.id) > 1
    ).limit(10).all()

    print("Duplicatas encontradas:")
    for d in dups:
        print(f"Mês/Ano: {d.mes_ano} | Cliente: {d.cliente} | Obrigação: {d.obrigacao} | Qtd: {d.qtd}")

    db.close()

if __name__ == '__main__':
    main()
