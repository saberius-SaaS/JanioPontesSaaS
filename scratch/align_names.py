from sqlalchemy import text
from app.database import SessionLocal

NOME_CORRETO = "JANIO PONTES CONTABILIDADE LTDA"
NOME_ORFAO = "JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA"
NOME_ORFAO_ENCODING = "JANIO PONTES CONTABILIDADE, SOLUÇÕE E NEGÓCIO LTDA" # por precaução

TABELAS = [
    "tarefas",
    "protocolos",
    "historico_tarefas",
    "solicitacoes",
]

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    
    # 1. Corrigir Cecilio Dec. e Interiores LTDA para a versão correta
    r_cecilio = db.execute(
        text("UPDATE tarefas SET cliente = 'CECILIO DECORACOES E INTERIORES LTDA' WHERE cliente = 'CECILIO DEC. E INTERIORES LTDA'")
    )
    print(f"tarefas (Cecilio): {r_cecilio.rowcount} atualizados")
    
    r_cecilio_p = db.execute(
        text("UPDATE protocolos SET cliente = 'CECILIO DECORACOES E INTERIORES LTDA' WHERE cliente = 'CECILIO DEC. E INTERIORES LTDA'")
    )
    print(f"protocolos (Cecilio): {r_cecilio_p.rowcount} atualizados")
    
    r_cecilio_h = db.execute(
        text("UPDATE historico_tarefas SET cliente = 'CECILIO DECORACOES E INTERIORES LTDA' WHERE cliente = 'CECILIO DEC. E INTERIORES LTDA'")
    )
    print(f"historico_tarefas (Cecilio): {r_cecilio_h.rowcount} atualizados")

    # 2. Reverter a mudança do Janio Pontes para o nome que está na tabela clientes (JANIO PONTES CONTABILIDADE LTDA)
    for tabela in TABELAS:
        # Tenta atualizar o nome com acento
        r = db.execute(
            text(f"UPDATE {tabela} SET cliente = :correto WHERE cliente = :orfa_1"),
            {"correto": NOME_CORRETO, "orfa_1": NOME_ORFAO}
        )
        # Tenta atualizar variações de encoding (caso existam)
        r2 = db.execute(
            text(f"UPDATE {tabela} SET cliente = :correto WHERE cliente ILIKE 'JANIO PONTES CONTABILIDADE, SOLU%'"),
            {"correto": NOME_CORRETO}
        )
        total = r.rowcount + r2.rowcount
        print(f"{tabela} (Janio): {total} atualizados para '{NOME_CORRETO}'")
        
    db.commit()
    print("\nAlineamento concluído.")
except Exception as e:
    db.rollback()
    print(f"Erro: {e}")
finally:
    db.close()
