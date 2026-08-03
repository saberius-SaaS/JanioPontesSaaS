import sys
import os
from sqlalchemy import text

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from app.database import SessionLocal
from app.models.cliente import Cliente
from app.models.tarefa import Tarefa, Protocolo, HistoricoTarefa, Solicitacao
from app.models.chat_cfo import SessaoChatCFO
from app.models.balancete import BalanceteAnalise

def backfill():
    db = SessionLocal()
    db.info["bypass_rls"] = True
    
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        
        tabelas = [
            ("Tarefas", Tarefa),
            ("Protocolos", Protocolo),
            ("Historico", HistoricoTarefa),
            ("Solicitacoes", Solicitacao),
            ("Sessoes Chat CFO", SessaoChatCFO),
            ("Balancetes Analise", BalanceteAnalise)
        ]
        
        # Cache para Clientes Legados criados por tenant
        legados_cache = {}
        
        for nome_tabela, model in tabelas:
            # Seleciona todos os registros com cliente_id nulo
            registros = db.query(model).filter(model.cliente_id == None).all()
            if not registros:
                print(f"Tabela {nome_tabela}: Nenhum registro com cliente_id nulo.")
                continue
                
            print(f"Tabela {nome_tabela}: Processando {len(registros)} registros...")
            
            atualizados = 0
            for reg in registros:
                nome_cliente = reg.cliente
                tenant_id = reg.tenant_id
                
                # Busca pelo cliente exato no mesmo tenant
                cliente_obj = db.query(Cliente).filter(
                    Cliente.cliente == nome_cliente,
                    Cliente.tenant_id == tenant_id
                ).first()
                
                if cliente_obj:
                    reg.cliente_id = cliente_obj.id
                    atualizados += 1
                else:
                    # Se não existe, mapeia para "Cliente Legado" daquele tenant
                    if tenant_id not in legados_cache:
                        # Busca se já criamos o Cliente Legado no banco para este tenant
                        legado = db.query(Cliente).filter(
                            Cliente.cliente == "Cliente Legado",
                            Cliente.tenant_id == tenant_id
                        ).first()
                        
                        if not legado:
                            # Criar novo Cliente Legado
                            legado = Cliente(
                                cliente="Cliente Legado",
                                status="INATIVO",
                                tenant_id=tenant_id
                            )
                            db.add(legado)
                            db.flush() # Gerar ID do legado
                            print(f"  Criado 'Cliente Legado' para o tenant {tenant_id}")
                        
                        legados_cache[tenant_id] = legado.id
                    
                    reg.cliente_id = legados_cache[tenant_id]
                    atualizados += 1
            
            print(f"Tabela {nome_tabela}: {atualizados} registros atualizados.")
        
        db.commit()
        print("Backfill concluído com sucesso!")
        
    except Exception as e:
        db.rollback()
        print(f"Erro durante o backfill: {e}")
        raise e
    finally:
        db.close()

if __name__ == "__main__":
    backfill()
