import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database import SessionLocal
from sqlalchemy import text
from app import models

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    # Query client HELBOR FLAT CLASS
    c = db.query(models.Cliente).filter(models.Cliente.cliente.ilike('%HELBOR%')).first()
    if c:
        print(f"Cliente: ID={c.id}, Nome={c.cliente}, Status={c.status}, TenantID={c.tenant_id}")
    else:
        print("Cliente HELBOR não encontrado.")
finally:
    db.close()
