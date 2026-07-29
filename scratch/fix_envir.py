"""Script para corrigir a ação ENVIR para ENVIAR e mostrar o resultado."""
from sqlalchemy import text
from app.database import SessionLocal

db = SessionLocal()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

print("=" * 60)
print("INICIANDO CORREÇÃO DO TYPO 'ENVIR'")
print("=" * 60)

# Corrigir tarefas ativas
res_t = db.execute(text("UPDATE tarefas SET acao = 'ENVIAR' WHERE acao = 'ENVIR'"))
print(f"Tarefas atualizadas: {res_t.rowcount}")

# Corrigir protocolos
res_p = db.execute(text("UPDATE protocolos SET acao = 'ENVIAR' WHERE acao = 'ENVIR'"))
print(f"Protocolos atualizados: {res_p.rowcount}")

# Corrigir histórico de tarefas
res_h = db.execute(text("UPDATE historico_tarefas SET acao = 'ENVIAR' WHERE acao = 'ENVIR'"))
print(f"Histórico de tarefas atualizado: {res_h.rowcount}")

# Corrigir regras_obrigacoes (caso alguma tenha sido alterada ou inserida incorretamente e não listada antes por case-sensitivity)
res_r = db.execute(text("UPDATE regras_obrigacoes SET acao = 'ENVIAR' WHERE acao = 'ENVIR' OR acao = 'envir'"))
print(f"Regras atualizadas: {res_r.rowcount}")

db.commit()
print("=" * 60)
print("CORREÇÃO EFETUADA COM SUCESSO!")
print("=" * 60)

db.close()
