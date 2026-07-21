"""Script para testar a query de revisoes e diagnosticar o erro."""
from app.database import SessionLocal
from sqlalchemy import text
from app import models

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

try:
    # Query da seção "validadas" (linhas 281-302 de tarefa.py)
    result = db.query(
        models.Protocolo,
        models.RegraObrigacao.revisao,
        models.Tarefa.mes_ano.label('t_mes_ano'),
        models.HistoricoTarefa.mes_ano.label('h_mes_ano'),
        models.Tarefa.notas_validacao.label('t_notas'),
        models.HistoricoTarefa.notas_validacao.label('h_notas')
    ).outerjoin(
        models.RegraObrigacao,
        (models.RegraObrigacao.tenant_id == models.Protocolo.tenant_id) &
        (models.RegraObrigacao.obrigacao == models.Protocolo.obrigacao)
    ).outerjoin(
        models.Tarefa,
        models.Tarefa.id_controle == models.Protocolo.id_tarefa
    ).outerjoin(
        models.HistoricoTarefa,
        models.HistoricoTarefa.id_controle == models.Protocolo.id_tarefa
    ).filter(
        models.RegraObrigacao.revisao == 'S',
        models.Protocolo.status_envio.in_(['ENVIADO', 'REJEITADO'])
    ).limit(5).all()
    print(f"Query validadas OK: {len(result)} results")
except Exception as e:
    print(f"ERRO na query validadas: {type(e).__name__}: {e}")

try:
    # Query da seção "revisoes" (linhas 258-265)
    result2 = db.query(models.Tarefa, models.Protocolo.link_arquivo).outerjoin(
        models.Protocolo,
        (models.Protocolo.tenant_id == models.Tarefa.tenant_id) &
        (models.Protocolo.protocolo == models.Tarefa.protocolo)
    ).filter(
        models.Tarefa.status == 'REVISAO'
    ).limit(5).all()
    print(f"Query revisoes OK: {len(result2)} results")
except Exception as e:
    print(f"ERRO na query revisoes: {type(e).__name__}: {e}")

db.close()
