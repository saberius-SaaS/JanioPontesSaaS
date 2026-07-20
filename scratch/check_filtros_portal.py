import sys
import os
import re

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
        
        # Buscar cliente
        cliente = db.query(models.Cliente).filter(
            models.Cliente.cliente == "ACO FORTE DIST FERRO E ACO LTDA"
        ).first()
        
        if not cliente:
            print("Cliente não encontrado.")
            return

        protocolos = db.query(models.Protocolo).filter(
            models.Protocolo.cliente == cliente.cliente
        ).all()
        
        print(f"Total de Protocolos: {len(protocolos)}")
        
        filtered_out = 0
        kept = 0
        
        for p in protocolos:
            acao_tipo = (p.acao or "").upper()
            if acao_tipo in ["ARQUIVAR", "AUDITAR"]:
                filtered_out += 1
                continue

            link_bruto = p.link_arquivo or ""
            base_link = re.sub(r'\[.*?\]', '', link_bruto).strip()
            links = [l.strip() for l in base_link.split(' | ') if l.strip().startswith('http')]
            
            if acao_tipo != "COMUNICAR" and len(links) == 0:
                filtered_out += 1
                continue
                
            kept += 1
            
        print(f"Filtrados (não aparecem no portal): {filtered_out}")
        print(f"Mantidos (aparecem no portal): {kept}")
        
    finally:
        db.close()

if __name__ == "__main__":
    check()
