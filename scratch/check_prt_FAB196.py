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
        
        prot_id = "PRT-20260717-FAB196"
        p = db.query(models.Protocolo).filter(
            models.Protocolo.protocolo == prot_id
        ).first()
        
        if p:
            print(f"Protocolo: {p.protocolo}")
            print(f"Cliente: {p.cliente}")
            print(f"Acao: {p.acao}")
            print(f"Link Arquivo: '{p.link_arquivo}'")
            print(f"Email: {p.email}")
            print(f"ID Tarefa: {p.id_tarefa}")
            
            if p.id_tarefa:
                t = db.query(models.Tarefa).filter(models.Tarefa.id_controle == p.id_tarefa).first()
                if not t:
                    t = db.query(models.HistoricoTarefa).filter(models.HistoricoTarefa.id_controle == p.id_tarefa).first()
                if t:
                    print(f"Status da Tarefa: {t.status}")
                    print(f"Notas Validação: {t.notas_validacao}")
        else:
            print(f"Protocolo {prot_id} não encontrado no banco.")
            
    finally:
        db.close()

if __name__ == "__main__":
    check()
