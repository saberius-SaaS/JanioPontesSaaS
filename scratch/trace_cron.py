import os
import sys
import datetime
from sqlalchemy import create_engine, text

# Force UTF-8 stdout
sys.stdout.reconfigure(encoding='utf-8')

# Setup database session
DATABASE_URL = "postgresql://app_user:AppUser%40%402026@35.196.169.166:5432/postgres"
engine = create_engine(DATABASE_URL)

with engine.connect() as conn:
    conn.execute(text("SET app.bypass_rls = 'on';"))
    
    # 1. Buscar todas as regras ativas do dia 1
    regras = conn.execute(text("""
        SELECT id, cliente_id, cliente_nome, dia_geracao, titulo_template, responsavel, email_override, departamento, tenant_id 
        FROM solicitacoes_recorrentes 
        WHERE dia_geracao = 1 AND ativo = true
    """)).fetchall()
    
    hoje = datetime.date(2026, 8, 3)
    
    print("--- Execução Detalhada de Cada Regra ---")
    for r in regras:
        print(f"\nRegra: {r.cliente_nome} | {r.titulo_template}")
        
        # Verificar se cliente existe
        cli = conn.execute(text("SELECT id, cliente, status, email, email_fiscal, email_contabil, email_pessoal, email_societario FROM clientes WHERE id = :cid"), {"cid": r.cliente_id}).fetchone()
        if not cli:
            print("   -> ERROR: Cliente não encontrado no banco.")
            continue
            
        # Determinar e-mail
        email_destino = r.email_override
        if not email_destino:
            dep_norm = str(r.departamento).upper()
            if "FISCAL" in dep_norm: email_destino = cli.email_fiscal
            elif "CONTABIL" in dep_norm: email_destino = cli.email_contabil
            elif "PESSOAL" in dep_norm: email_destino = cli.email_pessoal
            elif "SOCIETARIO" in dep_norm: email_destino = cli.email_societario
        if not email_destino:
            email_destino = cli.email
            
        print(f"   -> Email Destino: {email_destino}")
        
        # Verificar se já existe solicitação no dia de hoje
        hoje_inicio = datetime.datetime.combine(hoje, datetime.time.min)
        hoje_fim = datetime.datetime.combine(hoje, datetime.time.max)
        
        # Simular build_template_text
        titulo_resolvido = r.titulo_template.replace("{mes_anterior}", "07").replace("{ano_anterior}", "2026")
        
        ja_existe = conn.execute(text("""
            SELECT id, data, pedido FROM solicitacoes 
            WHERE tenant_id = :tenant_id
              AND cliente_id = :cliente_id
              AND data >= :hoje_inicio
              AND data <= :hoje_fim
              AND id_tarefa = 'AVULSA'
              AND pedido LIKE :titulo
        """), {
            "tenant_id": r.tenant_id,
            "cliente_id": r.cliente_id,
            "hoje_inicio": hoje_inicio,
            "hoje_fim": hoje_fim,
            "titulo": f"%{titulo_resolvido}%"
        }).fetchone()
        
        if ja_existe:
            print(f"   -> WARNING: Já existe solicitação gerada hoje (ID: {ja_existe.id})")
        else:
            print("   -> OK: Pronto para ser gerado (Sem duplicados)")
