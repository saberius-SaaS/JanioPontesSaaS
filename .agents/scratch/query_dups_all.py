import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from sqlalchemy import func, text
from app.database import SessionLocal
from app.models.tarefa import Tarefa

def main():
    db = SessionLocal()
    db.info["bypass_rls"] = True
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    dups = db.query(
        Tarefa.mes_ano, Tarefa.cliente, Tarefa.obrigacao, func.count(Tarefa.id).label('qtd')
    ).group_by(
        Tarefa.mes_ano, Tarefa.cliente, Tarefa.obrigacao
    ).having(
        func.count(Tarefa.id) > 1
    ).all()

    output_path = os.path.join(os.path.dirname(__file__), 'todas_duplicatas.md')
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("# Todas as Tarefas Duplicadas\n\n")
        f.write(f"**Total de grupos duplicados:** {len(dups)}\n\n")
        f.write("| Mês/Ano | Cliente | Obrigação | Qtd |\n")
        f.write("|---------|---------|-----------|-----|\n")
        for d in dups:
            f.write(f"| {d.mes_ano} | {d.cliente} | {d.obrigacao} | {d.qtd} |\n")
            
    print(f"Salvo em: {output_path}")

    db.close()

if __name__ == '__main__':
    main()
