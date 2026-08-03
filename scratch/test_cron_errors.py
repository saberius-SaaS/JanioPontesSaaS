import os
import sys
import asyncio
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Setup database session
DATABASE_URL = "postgresql://app_user:AppUser%40%402026@35.196.169.166:5432/postgres"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
db = SessionLocal()

# Import models
sys.path.append(os.path.abspath("."))
from app.models import SolicitacaoRecorrente, Cliente, Solicitacao
from app.core.cron_solicitacoes import run_cron_solicitacoes_recorrentes

async def main():
    db.info["bypass_rls"] = True
    
    # We run for the main tenant
    tenant_id = "fb5a8b2d-be4a-43b9-b72e-2b1d080e3c2e"
    
    print("--- Executando cron simulado com tratamento de erros visível ---")
    
    # Let's run the actual function logic line by line or capture the exception output
    import datetime
    import calendar
    from app.core.cron_solicitacoes import is_dia_util, get_next_business_day, build_template_text
    
    hoje = datetime.date(2026, 8, 3)
    
    regras = db.query(SolicitacaoRecorrente).filter(
        SolicitacaoRecorrente.tenant_id == tenant_id,
        SolicitacaoRecorrente.ativo == True
    ).all()
    
    for regra in regras:
        try:
            last_day = calendar.monthrange(hoje.year, hoje.month)[1]
            dia_alvo = min(regra.dia_geracao, last_day)
            
            data_alvo_bruta = datetime.date(hoje.year, hoje.month, dia_alvo)
            data_alvo_ajustada = get_next_business_day(data_alvo_bruta)
            
            if data_alvo_ajustada != hoje:
                continue
                
            print(f"\nTentando gerar para: {regra.cliente_nome}")
            
            cliente = db.query(Cliente).filter(Cliente.id == regra.cliente_id).first()
            if not cliente:
                print("   -> Pulei: Cliente nulo")
                continue
                
            titulo_resolvido = build_template_text(regra.titulo_template, hoje)
            descricao_resolvida = build_template_text(regra.descricao_template, hoje)
            
            print(f"   -> Titulo resolvido: {titulo_resolvido}")
            
            # Hierarquia de E-mail
            email_destino = regra.email_override
            if not email_destino:
                dep_norm = str(regra.departamento).upper()
                if "FISCAL" in dep_norm: email_destino = cliente.email_fiscal
                elif "CONTABIL" in dep_norm: email_destino = cliente.email_contabil
                elif "PESSOAL" in dep_norm: email_destino = cliente.email_pessoal
                elif "SOCIETARIO" in dep_norm: email_destino = cliente.email_societario
                
            if not email_destino:
                email_destino = cliente.email
                
            print(f"   -> Email destino: {email_destino}")
            
            # Disparo simulado
            print("   -> Simulando inserção no banco de dados...")
            hoje_inicio = datetime.datetime.combine(hoje, datetime.time.min)
            hoje_fim = datetime.datetime.combine(hoje, datetime.time.max)
            
            ja_existe = db.query(Solicitacao).filter(
                Solicitacao.tenant_id == tenant_id,
                Solicitacao.cliente_id == cliente.id,
                Solicitacao.data >= hoje_inicio,
                Solicitacao.data <= hoje_fim,
                Solicitacao.id_tarefa == "AVULSA",
                Solicitacao.pedido.like(f"%{titulo_resolvido}%")
            ).first()
            
            if ja_existe:
                print(f"   -> Já existe no banco (ID: {ja_existe.id})")
                continue
            
            # Tentar instanciar o objeto para ver se dá erro de validação ou de banco
            pedido_completo = f"Assunto: {titulo_resolvido}\n\n{descricao_resolvida}"
            nova_solicitacao = Solicitacao(
                id_legado=f"SOL-REC-{hoje.strftime('%Y%m%d%H%M%S')}-TEST",
                tenant_id=tenant_id,
                data=datetime.datetime.now(),
                cliente=cliente.cliente,
                cliente_id=cliente.id,
                email=email_destino,
                pedido=pedido_completo,
                id_tarefa="AVULSA",
                responsavel=regra.responsavel,
                status="PENDENTE"
            )
            print("   -> Objeto instanciado com sucesso!")
            
        except Exception as e:
            print(f"   -> ❌ ERRO CAPTURADO: {e}")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
