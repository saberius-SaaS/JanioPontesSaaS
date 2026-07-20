import sys
import os
from datetime import datetime, date

sys.path.append(os.getcwd())
from app.database import SessionLocal
from app import models
from sqlalchemy import text, func

def check():
    db = SessionLocal()
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        
        hoje = date.today()
        
        # Filtra protocolos criados hoje onde a acao e ENVIAR mas nao contem 'http' no link
        protocolos = db.query(models.Protocolo).filter(
            func.date(models.Protocolo.data) == hoje,
            models.Protocolo.acao == 'ENVIAR',
            ~models.Protocolo.link_arquivo.like('%http%')
        ).all()
        
        if not protocolos:
            print("Nenhum protocolo com erro (ENVIAR sem arquivo válido) encontrado hoje.")
            return
            
        print(f"Total de protocolos de hoje com erro (acao ENVIAR, sem anexo): {len(protocolos)}")
        print("-" * 50)
        
        for p in protocolos:
            print(f"Protocolo: {p.protocolo}")
            print(f"Cliente: {p.cliente}")
            print(f"Obrigacao: {p.obrigacao}")
            print(f"Email: {p.email}")
            print(f"Link Gravado: '{p.link_arquivo}'")
            print(f"Tarefa Original: {p.id_tarefa}")
            print("-" * 50)
            
    finally:
        db.close()

if __name__ == "__main__":
    check()
