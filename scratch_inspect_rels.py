from sqlalchemy import text
from app.database import SessionLocal
from app.models.cliente import Cliente
from app.models.reforma_tributaria import ClienteDossieReforma
import json

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    c = db.query(Cliente).filter(Cliente.cliente.ilike("%Marcos%")).first()
    d = db.query(ClienteDossieReforma).filter(ClienteDossieReforma.cliente_id == c.id).first()
    for rel in d.relatorios_anexados:
        print(f"RELATORIO: {rel.get('nome_arquivo')} | TIPO: {rel.get('tipo_relatorio')}")
        print("  DADOS:", json.dumps(rel.get("dados_extraidos"), indent=2))
finally:
    db.close()
