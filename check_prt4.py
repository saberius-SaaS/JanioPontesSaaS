from app.database import SessionLocal
from sqlalchemy import text
from app import models

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    t = db.query(models.Tarefa).filter(models.Tarefa.id_controle == 'ID_1780283052011818').first()
    if t:
        print(f"Tarefa Atual Status: {t.status}")
        print(f"Tarefa Notas de Validação: {t.notas_validacao}")
    else:
        print("Tarefa não encontrada na tabela ativa.")
        
finally:
    db.close()
