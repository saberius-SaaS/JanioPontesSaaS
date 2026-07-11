import sys
import os
sys.path.append(os.getcwd())
from app.database import SessionLocal
from app.models import Tarefa, HistoricoTarefa
from sqlalchemy import text

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

# Atualizar Tarefas
tarefas = db.query(Tarefa).filter(Tarefa.mes_ano == '07/2026', Tarefa.obrigacao.ilike('%DAS_MEI%')).all()
for t in tarefas:
    if t.vencimento and t.vencimento.month == 7 and t.vencimento.year == 2026:
        t.mes_ano = '06/2026'

# Atualizar Historico
historico = db.query(HistoricoTarefa).filter(HistoricoTarefa.mes_ano == '07/2026', HistoricoTarefa.obrigacao.ilike('%DAS_MEI%')).all()
for h in historico:
    if h.vencimento and h.vencimento.month == 7 and h.vencimento.year == 2026:
        h.mes_ano = '06/2026'

db.commit()
print("Atualizacao concluida com sucesso!")
