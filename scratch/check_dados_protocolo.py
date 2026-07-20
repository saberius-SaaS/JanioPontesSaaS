import sys
import os

# Adiciona o diretorio atual ao sys.path para importar os modulos da app
sys.path.append(os.getcwd())

from app.database import SessionLocal
from app import models
from sqlalchemy import text

def check():
    db = SessionLocal()
    try:
        # Bypass RLS (Obrigatorio no ambiente do GCS)
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        
        protocolos = db.query(models.Protocolo).filter(
            models.Protocolo.cliente == "ACO FORTE DIST FERRO E ACO LTDA"
        ).limit(10).all()
        
        print("Amostra de 10 Protocolos filtrados:")
        for p in protocolos:
            print(f"- Protocolo: {p.protocolo}")
            print(f"  Acao: {p.acao}")
            print(f"  Link Arquivo: {p.link_arquivo}")
            print("---")
            
    finally:
        db.close()

if __name__ == "__main__":
    check()
