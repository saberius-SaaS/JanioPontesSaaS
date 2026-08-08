from app.database import SessionLocal
from sqlalchemy import text
from app import models

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    p = db.query(models.Protocolo).filter(models.Protocolo.protocolo == 'PRT-20260720-278C8C').first()
    if p:
        print(f"Protocolo raw: {repr(p.protocolo)}")
        print(f"Ação raw: {repr(p.acao)}")
        print(f"Status raw: {repr(p.status_envio)}")
        print(f"Link Arquivo raw: {repr(p.link_arquivo)}")
        print(f"Baixa Auto: {p.baixa_automatica}")
    else:
        print("Not found")
finally:
    db.close()
