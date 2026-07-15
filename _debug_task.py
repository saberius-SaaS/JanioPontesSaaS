from sqlalchemy import text, extract, or_
from app.database import SessionLocal
from app.models import Protocolo, Tarefa, HistoricoTarefa

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on'"))

protocolos = db.query(
    Protocolo.protocolo,
    Protocolo.responsavel,
    Protocolo.id_tarefa
).filter(
    extract('month', Protocolo.data) == 6,
    extract('year', Protocolo.data) == 2026
).limit(10).all()

for p in protocolos:
    print(f"Protocolo: {p.protocolo}, Resp: '{p.responsavel}', ID Tarefa: {p.id_tarefa}")
    # let's find the email in historico
    t = db.query(HistoricoTarefa.responsavel).filter(HistoricoTarefa.id_controle == p.id_tarefa).first()
    if not t:
        t = db.query(Tarefa.responsavel).filter(Tarefa.id_controle == p.id_tarefa).first()
    print(f"   -> Email na Tarefa: {t[0] if t else 'N/A'}")

db.close()
