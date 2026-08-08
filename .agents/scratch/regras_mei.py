import sys
import os
sys.path.append(os.getcwd())
from app.database import SessionLocal
from app.models import RegraObrigacao
from sqlalchemy import text

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

regras = db.query(RegraObrigacao).filter(RegraObrigacao.obrigacao.ilike('%DAS_MEI%')).all()
for r in regras:
    print(f'Regra: {r.obrigacao} | Desloca: {r.desloca} | Dia: {r.dia}')
