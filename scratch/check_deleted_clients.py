import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database import SessionLocal
from sqlalchemy import text
from app import models

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    names = ["ARTHUR TIVERON", "NATHAN REZENDE SILVA", "DAVID LOPES", "SUPERMERCADO PADROEIRA LTDA"]
    for name in names:
        # Search anywhere in the name
        match = db.query(models.Cliente).filter(models.Cliente.cliente.ilike(f"%{name}%")).first()
        if match:
            print(f"Encontrado: Nome='{match.cliente}', ID={match.id}, Status={match.status}, Tenant={match.tenant_id}")
        else:
            # Let's search by parts
            first_word = name.split()[0]
            matches = db.query(models.Cliente).filter(models.Cliente.cliente.ilike(f"%{first_word}%")).all()
            if matches:
                print(f"Não encontrado para '{name}'. Parciais para '{first_word}':")
                for m in matches:
                    print(f"   -> Nome='{m.cliente}', ID={m.id}, Status={m.status}")
            else:
                print(f"Não encontrado para '{name}'. Nenhuma correspondência parcial.")
finally:
    db.close()
