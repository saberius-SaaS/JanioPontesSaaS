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
        
        if not t:
            # Check historico
            t = db.query(models.HistoricoTarefa).filter(
                models.HistoricoTarefa.id_controle == id_tarefa
            ).first()
            if t:
                print("Encontrado no HistoricoTarefa.")
            else:
                print(f"Tarefa {id_tarefa} não encontrada.")
                return
        else:
            print("Encontrado em Tarefa.")
            
        print(f"ID Controle: {t.id_controle}")
        print(f"Status: {t.status}")
        print(f"Acao: {t.acao}")
        print(f"Arquivos URL: '{t.arquivos_url}'")
            
    finally:
        db.close()

if __name__ == "__main__":
    check()
