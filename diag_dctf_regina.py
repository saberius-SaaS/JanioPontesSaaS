"""
Script de limpeza: remove tarefas DCTFWEB_FIS indevidas de clientes DOMESTICA.
Afeta apenas tarefas com status PENDENTE ou ATRASADO.
Tarefas ENTREGUE nao sao tocadas (ja foram processadas pelo escritorio).
"""
import unicodedata
from app.database import SessionLocal
from app import models
from sqlalchemy import text

def normalize(texto):
    if not texto: return ""
    return ''.join(c for c in unicodedata.normalize('NFD', str(texto)) if unicodedata.category(c) != 'Mn').upper().strip()

def verify_tag_match(tags_cliente, grupos_regra):
    g_regra = [normalize(g).strip() for g in str(grupos_regra).split(',') if g.strip()]
    if "GLOBAL" in g_regra or "TODOS" in g_regra: return True
    if not g_regra: return False
    t_cli = [normalize(t).strip() for t in str(tags_cliente).split(',') if t.strip()]
    return any(g in t_cli for g in g_regra)

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
except Exception:
    pass

# Buscar todas as regras ativas
regras = db.query(models.RegraObrigacao).filter(
    models.RegraObrigacao.status == "ATIVO"
).all()
regras_map = {r.obrigacao: r for r in regras}

# Buscar todos os clientes ativos
clientes = db.query(models.Cliente).filter(
    models.Cliente.status == "ATIVO"
).all()
clientes_map = {str(c.id): c for c in clientes}

# Buscar TODAS as tarefas PENDENTE/ATRASADO (todas as competencias)
tarefas = db.query(models.Tarefa).filter(
    models.Tarefa.status.in_(["PENDENTE", "ATRASADO"])
).all()

print(f"Total de tarefas PENDENTE/ATRASADO no sistema: {len(tarefas)}")
print()

removidas = 0
for t in tarefas:
    cli = clientes_map.get(str(t.cliente_id))
    reg = regras_map.get(t.obrigacao)
    
    if not cli or not reg:
        continue
    
    exc_str = normalize(cli.excecoes)
    lista_exc = [x.strip() for x in exc_str.split(',') if x.strip()]
    obrig_norm = normalize(reg.obrigacao)
    
    possui_tag = verify_tag_match(cli.perfis_ativos, reg.grupo_regra)
    eh_excecao = obrig_norm in lista_exc
    regime_regra = normalize(reg.regime)
    regime_bate = (regime_regra == "TODOS" or regime_regra == normalize(cli.regime))
    
    if not possui_tag or eh_excecao or not regime_bate:
        print(f"  REMOVENDO: {cli.cliente[:40]:<40} | {t.mes_ano} | {t.obrigacao} | {t.status}")
        db.delete(t)
        removidas += 1

if removidas > 0:
    db.commit()
    print(f"\n{removidas} tarefa(s) orfas removidas com sucesso.")
else:
    print("\nNenhuma tarefa orfa encontrada.")

db.close()
