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
        
        cnpj_busca = "19.086.553/0001-37"
        # Limpar mascara do cnpj para busca
        cnpj_limpo = ''.join(filter(str.isdigit, cnpj_busca))
        
        cliente = db.query(models.Cliente).filter(
            models.Cliente.cnpj.like(f"%{cnpj_limpo}%")
        ).first()
        
        if not cliente:
            print("Cliente não encontrado pelo CNPJ.")
            # Buscar por nome
            cliente = db.query(models.Cliente).filter(
                models.Cliente.cliente.ilike("%ACO FORTE%")
            ).first()
            if not cliente:
                print("Cliente não encontrado por nome também.")
                return

        print(f"Cliente Encontrado: {cliente.cliente}")
        print(f"CNPJ: {cliente.cnpj}")
        print(f"Email Principal: {cliente.email}")
        
        # Verificar protocolos
        protocolos = db.query(models.Protocolo).filter(
            models.Protocolo.cliente == cliente.cliente
        ).all()
        
        print(f"Total de Protocolos deste cliente: {len(protocolos)}")
        
        # Agrupar protocolos por email
        emails_protocolos = {}
        for p in protocolos:
            email_p = p.email or "N/A"
            emails_protocolos[email_p] = emails_protocolos.get(email_p, 0) + 1
            
        print("Emails nos protocolos encontrados:")
        for email, qtd in emails_protocolos.items():
            print(f"- {email}: {qtd}")
            
    finally:
        db.close()

if __name__ == "__main__":
    check()
