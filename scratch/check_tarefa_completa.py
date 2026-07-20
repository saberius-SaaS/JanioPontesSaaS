import sys
import os

sys.path.append(os.getcwd())
from app.database import SessionLocal
from app import models
from sqlalchemy import text

def check():
    db = SessionLocal()
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        
        id_tarefa = "ID_1780283052011818"
        t = db.query(models.Tarefa).filter(
            models.Tarefa.id_controle == id_tarefa
        ).first()
        
        is_historico = False
        if not t:
            t = db.query(models.HistoricoTarefa).filter(
                models.HistoricoTarefa.id_controle == id_tarefa
            ).first()
            is_historico = True
            
        if not t:
            print("Tarefa não encontrada.")
            return
            
        print(f"Tipo: {'HistoricoTarefa' if is_historico else 'Tarefa'}")
        print(f"Obrigacao: {t.obrigacao}")
        print(f"Departamento: {t.departamento}")
        print(f"Status: {t.status}")
        print(f"Acao: {t.acao}")
        print(f"Notas Validacao: {t.notas_validacao}")
            
    finally:
        db.close()

if __name__ == "__main__":
    check()
