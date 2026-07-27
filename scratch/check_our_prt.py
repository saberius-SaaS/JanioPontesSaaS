import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database import SessionLocal
from sqlalchemy import text
from app import models

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    # Let's query Protocolo
    p = db.query(models.Protocolo).filter(models.Protocolo.protocolo == 'PRT-20260724-62A7A7').first()
    if p:
        print(f"Protocolo: {p.protocolo}")
        print(f"Acao: {p.acao}")
        print(f"Status Envio: {p.status_envio}")
        print(f"Link Arquivo: {p.link_arquivo}")
        print(f"ID Tarefa: {p.id_tarefa}")
        print(f"Excluido: {getattr(p, 'excluido', 'N/A')}")
        print(f"Metadata/Cols: {p.__dict__}")
        
        # Let's query any Tarefa or HistoricoTarefa
        if p.id_tarefa:
            t = db.query(models.Tarefa).filter(models.Tarefa.id == p.id_tarefa).first()
            if t:
                print(f"Tarefa: ID={t.id}, Titulo={t.titulo}, Status={t.status}, Categoria={getattr(t, 'categoria', 'N/A')}, Tipo={getattr(t, 'tipo', 'N/A')}")
                print(f"Tarefa Dict: {t.__dict__}")
            else:
                print(f"Tarefa ID {p.id_tarefa} não encontrada na tabela de Tarefas.")
        
        h_list = db.query(models.HistoricoTarefa).filter(models.HistoricoTarefa.protocolo == p.protocolo).all()
        print(f"Quantidade de Históricos: {len(h_list)}")
        for h in h_list:
            print(f"Histórico Tarefa: ID={h.id} - Ação={h.acao} - Notas={h.notes_validacao if hasattr(h, 'notes_validacao') else getattr(h, 'notas_validacao', 'N/A')}")
    else:
        print("Protocolo não encontrado na tabela models.Protocolo.")
finally:
    db.close()
