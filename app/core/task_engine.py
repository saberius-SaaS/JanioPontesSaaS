import datetime
import calendar
import uuid
import unicodedata
import logging
from sqlalchemy import or_, text
from sqlalchemy.orm import Session
from app import models

logger = logging.getLogger(__name__)

FERIADOS_FIXOS = ["01/01", "21/04", "01/05", "07/09", "12/10", "02/11", "15/11", "25/12"]

def normalize(texto):
    if not texto: return ""
    return ''.join(c for c in unicodedata.normalize('NFD', str(texto)) if unicodedata.category(c) != 'Mn').upper().strip()

def is_dia_util(date_obj):
    if date_obj.weekday() >= 5: return False
    dia_mes = date_obj.strftime("%d/%m")
    if dia_mes in FERIADOS_FIXOS: return False
    return True

def get_enesimo_dia_util(ano, mes, n):
    data = datetime.date(ano, mes, 1)
    count = 0
    while data.month == mes:
        if is_dia_util(data):
            count += 1
            if count == n:
                return data
        data += datetime.timedelta(days=1)
    last_day = calendar.monthrange(ano, mes)[1]
    return datetime.date(ano, mes, last_day)

def calcular_data_complexa(competencia_date, dia_regra, desloca, antecipa_fds):
    if not dia_regra: return None
    try:
        desloca = int(desloca) if desloca else 0
        mes_total = competencia_date.month + desloca - 1
        ano_destino = competencia_date.year + (mes_total // 12)
        mes_destino = (mes_total % 12) + 1
        
        dia_str = str(dia_regra).upper().strip()
        
        if "U" in dia_str:
            n_dia = int(dia_str.replace("U", ""))
            data_final = get_enesimo_dia_util(ano_destino, mes_destino, n_dia)
        else:
            dia_fixo = int(dia_str)
            last_day = calendar.monthrange(ano_destino, mes_destino)[1]
            if dia_fixo > last_day: dia_fixo = last_day
            data_final = datetime.date(ano_destino, mes_destino, dia_fixo)
            if normalize(antecipa_fds) == "S":
                if data_final.weekday() == 6:
                    data_final -= datetime.timedelta(days=2)
                elif data_final.weekday() == 5:
                    data_final -= datetime.timedelta(days=1)
                    
        return data_final
    except Exception:
        return None

def verify_tag_match(tags_cliente, grupos_regra):
    g_regra = [normalize(g).strip() for g in str(grupos_regra).split(',') if g.strip()]
    if "GLOBAL" in g_regra or "TODOS" in g_regra: return True
    if not g_regra: return False
    t_cli = [normalize(t).strip() for t in str(tags_cliente).split(',') if t.strip()]
    return any(g in t_cli for g in g_regra)

def obter_ou_criar_obrigacao_id(db: Session, tenant_id, nome: str, departamento: str = None, exige_comprovante: bool = False):
    """Resolve o ID da obrigação no catálogo (ou cria se não existir) para evitar FK nula em Tarefa."""
    ob_db = db.query(models.Obrigacao).filter(
        models.Obrigacao.tenant_id == tenant_id,
        models.Obrigacao.nome == nome
    ).first()
    if not ob_db:
        ob_db = models.Obrigacao(
            tenant_id=tenant_id,
            nome=nome,
            departamento=departamento,
            status="ATIVO",
            exige_comprovante=bool(exige_comprovante)
        )
        db.add(ob_db)
        db.flush()
    return ob_db.id


def run_task_engine(db: Session, tenant_id: str, force_competencia=None, filter_obrigacao=None):
    """
    Gera tarefas baseado nos clientes e regras (Híbrido Whitelist/Blacklist).
    SEM NENHUM ENVIO DE E-MAIL (Apenas manipulação do Banco de Dados).
    """
    if force_competencia:
        hoje = force_competencia
    else:
        hoje = datetime.date.today()
        
    inicio_mes = datetime.date(hoje.year, hoje.month, 1)
    mes_ano_ref = inicio_mes.strftime("%m/%Y")
    
    # Trava transacional exclusiva por tenant e competência no PostgreSQL
    # Garante que execuções concorrentes do motor de tarefas sejam serializadas
    if db.bind and db.bind.dialect.name == "postgresql":
        try:
            lock_key = f"task_engine_{tenant_id}_{mes_ano_ref}"
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": lock_key})
        except Exception as e:
            logger.warning(f"Não foi possível obter advisory lock no PostgreSQL: {e}")
    
    clientes = db.query(models.Cliente).filter(models.Cliente.tenant_id == tenant_id, models.Cliente.status == "ATIVO").all()
    query_regras = db.query(models.RegraObrigacao).filter(
        models.RegraObrigacao.tenant_id == tenant_id,
        models.RegraObrigacao.status == "ATIVO"
    )
    if filter_obrigacao:
        query_regras = query_regras.filter(models.RegraObrigacao.obrigacao == filter_obrigacao)
    regras = query_regras.all()

    # Garante que todas as regras ativas possuam obrigacao_id preenchido (evita NotNullViolation em tarefas)
    for reg in regras:
        if not reg.obrigacao_id:
            reg.obrigacao_id = obter_ou_criar_obrigacao_id(
                db,
                tenant_id,
                reg.obrigacao,
                departamento=reg.departamento,
                exige_comprovante=bool(reg.exige_comprovante),
            )
    
    novas = 0
    atualizadas = 0
    cache_inseridas = set()
    
    for cli in clientes:
        exc_str = normalize(cli.excecoes)
        lista_excecoes = [x.strip() for x in exc_str.split(',') if x.strip()]
        cli_regime = normalize(cli.regime)
        
        # Filtro de data de entrada: não gera tarefas para competências anteriores ao mês de entrada
        if cli.data_entrada:
            entrada_inicio = datetime.date(cli.data_entrada.year, cli.data_entrada.month, 1)
            if inicio_mes < entrada_inicio:
                continue  # Pula este cliente para esta competência
        
        for reg in regras:
            obrig_norm = normalize(reg.obrigacao)
            
            # Whitelist e Blacklist
            possui_tag = verify_tag_match(cli.perfis_ativos, reg.grupo_regra)
            eh_excecao = obrig_norm in lista_excecoes
            regimes_regra = [r.strip() for r in normalize(reg.regime).split(',') if r.strip()]
            regime_bate = (not regimes_regra or "TODOS" in regimes_regra or cli_regime in regimes_regra)
            
            meses_str = str(reg.meses or "")
            mes_bate = False
            if not meses_str.strip():
                mes_bate = True
            else:
                try:
                    meses_arr = [int(m.strip()) for m in meses_str.split(',') if m.strip()]
                    if inicio_mes.month in meses_arr: mes_bate = True
                except:
                    mes_bate = True
            
            if possui_tag and not eh_excecao and regime_bate and mes_bate:
                dt_prazo = calcular_data_complexa(inicio_mes, reg.dia, reg.desloca, reg.antecipa_fds)
                if not dt_prazo: continue
                
                dt_legal = calcular_data_complexa(inicio_mes, reg.vencimento_legal, reg.desloca, reg.antecipa_fds) if reg.vencimento_legal else dt_prazo
                
                chave_cache = (tenant_id, mes_ano_ref, str(cli.id), str(reg.obrigacao_id))
                if chave_cache in cache_inseridas:
                    continue

                tarefa_existente = db.query(models.Tarefa).filter(
                    models.Tarefa.tenant_id == tenant_id,
                    models.Tarefa.mes_ano == mes_ano_ref,
                    models.Tarefa.obrigacao_id == reg.obrigacao_id,
                    models.Tarefa.cliente_id == cli.id
                ).first()
                
                if not tarefa_existente:
                    historico_existente = db.query(models.HistoricoTarefa).filter(
                        models.HistoricoTarefa.tenant_id == tenant_id,
                        models.HistoricoTarefa.obrigacao == reg.obrigacao,
                        or_(
                            models.HistoricoTarefa.cliente_id == cli.id,
                            models.HistoricoTarefa.cliente == cli.cliente
                        ),
                        or_(
                            models.HistoricoTarefa.mes_ano == mes_ano_ref,
                            models.HistoricoTarefa.mes_ano == f"01/{mes_ano_ref}",
                            models.HistoricoTarefa.mes_ano.endswith(mes_ano_ref)
                        )
                    ).first()
                    if historico_existente:
                        continue
                
                dep_norm = normalize(reg.departamento)
                resp = "SISTEMA"
                if "FISCAL" in dep_norm: resp = cli.fiscal or resp
                elif "CONTABIL" in dep_norm: resp = cli.contabil or resp
                elif "PESSOAL" in dep_norm: resp = cli.pessoal or resp
                elif "SOCIETARIO" in dep_norm: resp = cli.societario or resp
                
                if not tarefa_existente:
                    nova_tarefa = models.Tarefa(
                        tenant_id=tenant_id,
                        mes_ano=mes_ano_ref,
                        cliente_id=cli.id,
                        obrigacao_id=reg.obrigacao_id,
                        vencimento=dt_prazo,
                        vencimento_legal=dt_legal,
                        departamento=reg.departamento,
                        status="ATRASADO" if dt_prazo < hoje else "PENDENTE",
                        acao=reg.acao,
                        responsavel=resp,
                        id_controle=str(uuid.uuid4()),
                        nivel=cli.nivel
                    )
                    db.add(nova_tarefa)
                    cache_inseridas.add(chave_cache)
                    novas += 1
                else:
                    if not tarefa_existente.cliente_id:
                        tarefa_existente.cliente_id = cli.id
                    if not tarefa_existente.obrigacao_id:
                        tarefa_existente.obrigacao_id = reg.obrigacao_id
                    if tarefa_existente.status in ["PENDENTE", "ATRASADO"]:
                        tarefa_existente.vencimento = dt_prazo
                        tarefa_existente.vencimento_legal = dt_legal
                        tarefa_existente.responsavel = resp
                        tarefa_existente.status = "ATRASADO" if dt_prazo < hoje else "PENDENTE"
                        atualizadas += 1

    # --- Fase de limpeza: remover tarefas órfãs ---
    # Tarefas PENDENTE/ATRASADO que não correspondem mais ao perfil atual do cliente
    tarefas_ativas = db.query(models.Tarefa).filter(
        models.Tarefa.tenant_id == tenant_id,
        models.Tarefa.mes_ano == mes_ano_ref,
        models.Tarefa.status.in_(["PENDENTE", "ATRASADO"])
    ).all()

    regras_map = {r.obrigacao: r for r in regras}
    regras_by_id = {str(r.obrigacao_id): r for r in regras if r.obrigacao_id}
    clientes_map = {str(c.id): c for c in clientes}
    removidas = 0

    for tarefa in tarefas_ativas:
        cli = clientes_map.get(str(tarefa.cliente_id))
        reg = regras_by_id.get(str(tarefa.obrigacao_id)) or regras_map.get(tarefa.obrigacao)

        if not cli or not reg:
            continue

        exc_str = normalize(cli.excecoes)
        lista_exc = [x.strip() for x in exc_str.split(',') if x.strip()]
        obrig_norm = normalize(reg.obrigacao)

        possui_tag = verify_tag_match(cli.perfis_ativos, reg.grupo_regra)
        eh_excecao = obrig_norm in lista_exc
        regimes_regra = [r.strip() for r in normalize(reg.regime).split(',') if r.strip()]
        regime_bate = (not regimes_regra or "TODOS" in regimes_regra or normalize(cli.regime) in regimes_regra)

        if not possui_tag or eh_excecao or not regime_bate:
            db.delete(tarefa)
            removidas += 1
                        
    db.commit()
    return {"mes_referencia": mes_ano_ref, "novas": novas, "atualizadas": atualizadas, "removidas": removidas}

