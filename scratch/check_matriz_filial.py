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
        
        # Buscar por nome "ACO FORTE"
        clientes = db.query(models.Cliente).filter(
            models.Cliente.cliente.ilike("%ACO FORTE%")
        ).all()
        
        print(f"Encontrados {len(clientes)} clientes com 'ACO FORTE':")
        for c in clientes:
            print(f"- {c.cliente} (CNPJ: {c.cnpj})")
            
            # Verificar protocolos
            protocolos = db.query(models.Protocolo).filter(
                models.Protocolo.cliente == c.cliente
            ).all()
            print(f"  -> Total de Protocolos: {len(protocolos)}")
            
    finally:
        db.close()

if __name__ == "__main__":
    check()
