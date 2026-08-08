import sys
import os
from sqlalchemy import text
from sqlalchemy.orm import Session

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import SessionLocal
from app import models

def main():
    db: Session = SessionLocal()
    try:
        # Injetar bypass RLS conforme regras de segurança do sistema
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        
        print("Checking for null cliente_id or obrigacao_id in active tables...")
        
        # 1. Tarefas
        null_cli_tarefas = db.query(models.Tarefa).filter(models.Tarefa.cliente_id == None).count()
        null_ob_tarefas = db.query(models.Tarefa).filter(models.Tarefa.obrigacao_id == None).count()
        print(f"Tarefa - Null cliente_id: {null_cli_tarefas}, Null obrigacao_id: {null_ob_tarefas}")
        
        # 2. Solicitacoes
        null_cli_sol = db.query(models.Solicitacao).filter(models.Solicitacao.cliente_id == None).count()
        print(f"Solicitacao - Null cliente_id: {null_cli_sol}")
        
        # 3. SessoesChatCFO
        null_cli_chat = db.query(models.SessaoChatCFO).filter(models.SessaoChatCFO.cliente_id == None).count()
        print(f"SessaoChatCFO - Null cliente_id: {null_cli_chat}")
        
        # 4. BalanceteAnalise
        null_cli_bal = db.query(models.BalanceteAnalise).filter(models.BalanceteAnalise.cliente_id == None).count()
        print(f"BalanceteAnalise - Null cliente_id: {null_cli_bal}")
        
    except Exception as e:
        print(f"Error checking DB: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    main()
