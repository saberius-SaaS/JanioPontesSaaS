import os
import sys

# Adiciona a raiz do projeto ao path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database import SessionLocal
from app.models import Tarefa, HistoricoTarefa, Equipe

def main():
    db = SessionLocal()
    db.info['bypass_rls'] = True
    
    # 1. Carregar as equipes ativas e mapeá-las por departamento
    equipes = db.query(Equipe).all()
    mapa_equipes = {}
    for eq in equipes:
        depto = eq.departamento.upper() if eq.departamento else None
        if depto and depto not in mapa_equipes:
            # Usaremos a primeira equipe encontrada para o departamento como padrão
            mapa_equipes[depto] = eq.nome

    print(f"Equipes mapeadas por departamento: {mapa_equipes}")

    # 2. Identificar tarefas e históricos com '@' no responsável
    tarefas = db.query(Tarefa).filter(Tarefa.responsavel.like('%@%')).all()
    historicos = db.query(HistoricoTarefa).filter(HistoricoTarefa.responsavel.like('%@%')).all()

    print(f"Encontrados: {len(tarefas)} tarefas e {len(historicos)} históricos com e-mails nos responsáveis.")

    # 3. Aplicar a atualização
    updates_tarefa = 0
    for t in tarefas:
        depto = t.departamento.upper() if t.departamento else None
        if depto in mapa_equipes:
            t.responsavel = mapa_equipes[depto]
            updates_tarefa += 1

    updates_historico = 0
    for h in historicos:
        depto = h.departamento.upper() if h.departamento else None
        if depto in mapa_equipes:
            h.responsavel = mapa_equipes[depto]
            updates_historico += 1

    # Salvando as alterações no banco de dados
    db.commit()

    print(f"Manutenção (Executada): {updates_tarefa} tarefas e {updates_historico} históricos foram atualizados para o nome da equipe.")
    db.close()

if __name__ == "__main__":
    main()
