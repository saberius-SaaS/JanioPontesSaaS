import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database import SessionLocal
from sqlalchemy import text
from app import models

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    # 1. Encontrar o cliente HELBOR FLAT CLASS
    cliente = db.query(models.Cliente).filter(models.Cliente.cliente == 'HELBOR FLAT CLASS').first()
    if not cliente:
        print("Cliente HELBOR FLAT CLASS não encontrado.")
        sys.exit(1)
        
    print(f"Cliente encontrado: ID={cliente.id}, Nome={cliente.cliente}")

    # 2. Encontrar o protocolo
    p = db.query(models.Protocolo).filter(models.Protocolo.protocolo == 'PRT-20260724-62A7A7').first()
    if not p:
        print("Protocolo PRT-20260724-62A7A7 não encontrado.")
        sys.exit(1)
        
    print(f"Protocolo encontrado: ID={p.id}, Atual cliente_id={p.cliente_id}")
    
    # 3. Encontrar a tarefa pelo id_controle
    t = db.query(models.Tarefa).filter(models.Tarefa.id_controle == p.id_tarefa).first()
    if t:
        print(f"Tarefa encontrada: ID={t.id}, id_controle={t.id_controle}, atual cliente_id={t.cliente_id}")
    else:
        print(f"Tarefa com id_controle={p.id_tarefa} não encontrada na tabela de tarefas.")
        
    # 4. Atualizar o cliente_id no protocolo e na tarefa
    p.cliente_id = cliente.id
    print(f"Protocolo cliente_id atualizado para: {p.cliente_id}")
    
    if t:
        t.cliente_id = cliente.id
        print(f"Tarefa cliente_id atualizado para: {t.cliente_id}")
        
    db.commit()
    print("Alterações salvas com sucesso no banco de dados!")
    
finally:
    db.close()
