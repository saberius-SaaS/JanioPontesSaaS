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
        
        p = db.query(models.Protocolo).filter(
            models.Protocolo.protocolo == "PRT-20260720-278C8C"
        ).first()
        
        if p:
            print(f"Protocolo: {p.protocolo}")
            print(f"Cliente: {p.cliente}")
            print(f"Acao: {p.acao}")
            print(f"Link Arquivo: '{p.link_arquivo}'")
            print(f"Email: {p.email}")
            print(f"ID Tarefa: {p.id_tarefa}")
        else:
            print("Protocolo PRT-20260720-278C8C não encontrado no banco.")
            
    finally:
        db.close()

if __name__ == "__main__":
    check()
