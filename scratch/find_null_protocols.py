import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database import SessionLocal
from sqlalchemy import text
from app import models

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    # Query protocols with null cliente_id
    null_protocols = db.query(models.Protocolo).filter(
        models.Protocolo.cliente_id == None
    ).all()
    
    print(f"Total de protocolos com cliente_id nulo: {len(null_protocols)}")
    
    mappable_count = 0
    for p in null_protocols:
        # Try to find a matching client
        cliente = db.query(models.Cliente).filter(
            models.Cliente.tenant_id == p.tenant_id,
            models.Cliente.cliente == p.cliente
        ).first()
        
        status_map = "Mapeável" if cliente else "Não mapeável (Cliente não encontrado pelo nome exato)"
        if cliente:
            mappable_count += 1
            
        print(f"- Protocolo: {p.protocolo} | Cliente: {p.cliente} | Obrigação: {p.obrigacao} | Data: {p.data} | Status: {status_map}")
        
    print(f"\nTotal mapeáveis: {mappable_count} de {len(null_protocols)}")

finally:
    db.close()
