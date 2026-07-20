from app.database import SessionLocal
from sqlalchemy import text
from app import models

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    t = db.query(models.HistoricoTarefa).filter(models.HistoricoTarefa.protocolo == 'PRT-20260720-278C8C').first()
    if t:
        print(f"Histórico ID Controle: {t.id_controle}")
        print(f"Histórico Status: {t.status}")
        
    p = db.query(models.Protocolo).filter(models.Protocolo.protocolo == 'PRT-20260720-278C8C').first()
    if p:
        print(f"Protocolo Status Envio: {p.status_envio}")
        print(f"Protocolo Link Arquivo: {repr(p.link_arquivo)}")
        print(f"Protocolo Data: {p.data}")
finally:
    db.close()
