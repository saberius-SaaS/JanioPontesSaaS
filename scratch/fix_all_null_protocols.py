import sys
import os
import re
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database import SessionLocal
from sqlalchemy import text
from app import models

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    # Query all protocols with null cliente_id
    null_protocols = db.query(models.Protocolo).filter(
        models.Protocolo.cliente_id == None
    ).all()
    
    print(f"Buscando correções para {len(null_protocols)} protocolos...\n")
    
    updated_count = 0
    for p in null_protocols:
        # First try exact match
        cliente = db.query(models.Cliente).filter(
            models.Cliente.tenant_id == p.tenant_id,
            models.Cliente.cliente == p.cliente
        ).first()
        
        # If not found, try case-insensitive and trimmed match
        if not cliente and p.cliente:
            cliente_name_clean = p.cliente.strip()
            cliente = db.query(models.Cliente).filter(
                models.Cliente.tenant_id == p.tenant_id,
                models.Cliente.cliente.ilike(cliente_name_clean)
            ).first()
            
        # If still not found, try searching with wildcard
        if not cliente and p.cliente:
            # Try to match the first few words
            words = [w for w in re.split(r'\s+', p.cliente.strip()) if len(w) > 2]
            if words:
                search_pattern = f"%{words[0]}%"
                cliente = db.query(models.Cliente).filter(
                    models.Cliente.tenant_id == p.tenant_id,
                    models.Cliente.cliente.ilike(search_pattern)
                ).first()
        
        if cliente:
            # Update the protocol
            p.cliente_id = cliente.id
            
            # Also find the associated task if exists and update it
            if p.id_tarefa:
                t = db.query(models.Tarefa).filter(models.Tarefa.id_controle == p.id_tarefa).first()
                if t:
                    t.cliente_id = cliente.id
                    print(f"-> Protocolo {p.protocolo} e Tarefa {t.id_controle} associados ao cliente '{cliente.cliente}' (ID: {cliente.id})")
                else:
                    print(f"-> Protocolo {p.protocolo} associado ao cliente '{cliente.cliente}' (ID: {cliente.id}) [Tarefa não encontrada]")
            else:
                print(f"-> Protocolo {p.protocolo} associado ao cliente '{cliente.cliente}' (ID: {cliente.id}) [Sem ID tarefa]")
                
            updated_count += 1
        else:
            print(f"x-> Não foi possível mapear o protocolo {p.protocolo} (Cliente: '{p.cliente}')")
            
    if updated_count > 0:
        db.commit()
        print(f"\nSucesso: {updated_count} de {len(null_protocols)} protocolos foram corrigidos no banco de dados!")
    else:
        print("\nNenhuma alteração pendente realizada.")

finally:
    db.close()
