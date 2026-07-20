from app.database import SessionLocal
from sqlalchemy import text
from app import models

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    p = db.query(models.Protocolo).filter(models.Protocolo.protocolo == 'PRT-20260720-278C8C').first()
    if p:
        print(f"Protocolo: {p.protocolo}")
        print(f"Ação: {p.acao}")
        print(f"Status Envio: {p.status_envio}")
        print(f"Link Arquivo: {p.link_arquivo}")
        print(f"ID Tarefa: {p.id_tarefa}")
        
        t = db.query(models.HistoricoTarefa).filter(models.HistoricoTarefa.protocolo == p.protocolo).first()
        if t:
            print(f"Histórico Tarefa: {t.id} - Ação: {t.acao} - Notas: {t.notas_validacao}")
    else:
        print("Protocolo não encontrado.")
finally:
    db.close()
