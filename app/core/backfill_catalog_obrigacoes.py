import sys
import os
from sqlalchemy import text

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from app.database import SessionLocal
from app.models.obrigacao import Obrigacao
from app.models.regra import RegraObrigacao
from app.models.tipo_tarefa import TipoTarefaAvulsa
from app.models.tarefa import Tarefa, Protocolo, HistoricoTarefa

def backfill_catalog():
    db = SessionLocal()
    db.info["bypass_rls"] = True
    
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        
        # Encontrar todas as obrigações e seus departamentos correspondentes por tenant
        unique_obrigaacoes = {} # (tenant_id, nome) -> departamento
        
        # 1. De RegraObrigacao
        regras = db.query(RegraObrigacao.tenant_id, RegraObrigacao.obrigacao, RegraObrigacao.departamento).all()
        for tenant_id, obrigacao, departamento in regras:
            if obrigacao:
                key = (tenant_id, obrigacao.strip())
                if key not in unique_obrigaacoes or not unique_obrigaacoes[key]:
                    unique_obrigaacoes[key] = departamento
                    
        # 2. De TipoTarefaAvulsa
        tipos = db.query(TipoTarefaAvulsa.tenant_id, TipoTarefaAvulsa.nome, TipoTarefaAvulsa.departamento).all()
        for tenant_id, nome, departamento in tipos:
            if nome:
                key = (tenant_id, nome.strip())
                if key not in unique_obrigaacoes or not unique_obrigaacoes[key]:
                    unique_obrigaacoes[key] = departamento
                    
        # 3. De Tarefa
        tarefas = db.query(Tarefa.tenant_id, Tarefa.obrigacao, Tarefa.departamento).distinct().all()
        for tenant_id, obrigacao, departamento in tarefas:
            if obrigacao:
                key = (tenant_id, obrigacao.strip())
                if key not in unique_obrigaacoes or not unique_obrigaacoes[key]:
                    unique_obrigaacoes[key] = departamento
                    
        # 4. De Protocolo
        protocolos = db.query(Protocolo.tenant_id, Protocolo.obrigacao).distinct().all()
        for tenant_id, obrigacao in protocolos:
            if obrigacao:
                key = (tenant_id, obrigacao.strip())
                if key not in unique_obrigaacoes:
                    unique_obrigaacoes[key] = None
                    
        # 5. De HistoricoTarefa
        historico = db.query(HistoricoTarefa.tenant_id, HistoricoTarefa.obrigacao, HistoricoTarefa.departamento).distinct().all()
        for tenant_id, obrigacao, departamento in historico:
            if obrigacao:
                key = (tenant_id, obrigacao.strip())
                if key not in unique_obrigaacoes or not unique_obrigaacoes[key]:
                    unique_obrigaacoes[key] = departamento
                    
        print(f"Total de obrigações distintas detectadas nos dados: {len(unique_obrigaacoes)}")
        
        criados = 0
        for (tenant_id, nome), depto in unique_obrigaacoes.items():
            # Verifica se já existe no catálogo
            existente = db.query(Obrigacao).filter(
                Obrigacao.nome == nome,
                Obrigacao.tenant_id == tenant_id
            ).first()
            
            if not existente:
                nova = Obrigacao(
                    tenant_id=tenant_id,
                    nome=nome,
                    departamento=depto,
                    status="ATIVO"
                )
                db.add(nova)
                criados += 1
                
        db.commit()
        print(f"Catálogo populado com sucesso! {criados} novas obrigações inseridas.")
        
    except Exception as e:
        db.rollback()
        print(f"Erro durante backfill do catálogo: {e}")
        raise e
    finally:
        db.close()

if __name__ == "__main__":
    backfill_catalog()
