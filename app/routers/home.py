"""Roteador de endpoints centrais, dashboard raiz, health check e badges.
"""
from datetime import date, timedelta
from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import func, case, or_, not_, select, union_all, extract as sa_extract

from app import models
from app.database import get_db
from app.api.deps import require_login, get_user_from_cookie
from app.core.timezone import agora_br, formatar_brasilia

router = APIRouter(tags=["Home & Central"])

templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia


@router.get("/health")
async def health_check():
    """Health check endpoint leve, sem DB (utilizado pelo probe do Cloud Run)."""
    return {"status": "ok"}


@router.get("/", response_class=HTMLResponse)
async def root(
    request: Request, 
    departamento: str = None,
    periodo: str = None,
    tipo_pesquisa: str = "vencimento",
    db: Session = Depends(get_db)
):
    """Página inicial e dashboard operacional de tarefas e equipes."""
    current_user = get_user_from_cookie(request, db)
    if not current_user or not current_user.ativo:
        return templates.TemplateResponse(request, "institucional/home.html", {"request": request})

    hoje = date.today()
    
    # Buscar meses que possuem tarefas pendentes
    periodos_db = db.query(models.Tarefa.mes_ano).filter(
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status.notin_(['ENTREGUE'])
    ).distinct().all()
    
    periodos_lista = [p[0] for p in periodos_db if p[0]]
    
    # Garantir que o mês atual sempre esteja na lista para não ficar vazia
    mes_atual_str = f"{hoje.month:02d}/{hoje.year}"
    if mes_atual_str not in periodos_lista:
        periodos_lista.append(mes_atual_str)
        
    # Ordenar cronologicamente (Ano, depois Mês)
    def parse_mes_ano(ma):
        try:
            m, y = map(int, ma.split('/'))
            return (y, m)
        except Exception:
            return (0, 0)
            
    periodos_lista.sort(key=parse_mes_ano)
    periodos = periodos_lista
        
    periodo_selecionado = periodo if periodo else f"{hoje.month:02d}/{hoje.year}"
    
    filtro_periodo = []
    filtro_periodo_hist = []
    
    if periodo_selecionado != 'todos':
        if tipo_pesquisa == 'vencimento':
            try:
                mes, ano = periodo_selecionado.split('/')
                filtro_periodo = [
                    sa_extract('month', models.Tarefa.vencimento) == int(mes),
                    sa_extract('year', models.Tarefa.vencimento) == int(ano)
                ]
                filtro_periodo_hist = [
                    sa_extract('month', models.HistoricoTarefa.vencimento) == int(mes),
                    sa_extract('year', models.HistoricoTarefa.vencimento) == int(ano)
                ]
            except ValueError:
                filtro_periodo = [models.Tarefa.mes_ano == periodo_selecionado]
                filtro_periodo_hist = [models.HistoricoTarefa.mes_ano == periodo_selecionado]
        else:
            filtro_periodo = [models.Tarefa.mes_ano == periodo_selecionado]
            filtro_periodo_hist = [models.HistoricoTarefa.mes_ano == periodo_selecionado]

    # Buscar lista de departamentos disponíveis para o filtro
    departamentos_db = db.query(models.Equipe.departamento).filter(
        models.Equipe.tenant_id == current_user.tenant_id
    ).distinct().order_by(models.Equipe.departamento).all()
    departamentos_lista = [d[0] for d in departamentos_db if d[0]]

    # Preparar filtro base
    filtro_depto = []
    if departamento and departamento != 'TODOS':
        filtro_depto = [models.Tarefa.departamento == departamento]
        
    filtro_depto_hist = []
    if departamento and departamento != 'TODOS':
        filtro_depto_hist = [models.HistoricoTarefa.departamento == departamento]

    # Pendentes do período
    filtro_pendentes = [
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status.notin_(['ENTREGUE'])
    ] + filtro_periodo
        
    pendentes = db.query(models.Tarefa).filter(
        *filtro_pendentes,
        *filtro_depto
    ).count()

    # Entregas do período: ENTREGUE na fila ativa + histórico
    filtro_entregues = [
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status == 'ENTREGUE'
    ] + filtro_periodo

    entregues_ativas = db.query(models.Tarefa).filter(
        *filtro_entregues,
        *filtro_depto
    ).count()
    
    filtro_entregues_hist = [
        models.HistoricoTarefa.tenant_id == current_user.tenant_id,
        models.HistoricoTarefa.status == 'ENTREGUE'
    ] + filtro_periodo_hist

    entregues_historico = db.query(models.HistoricoTarefa).filter(
        *filtro_entregues_hist,
        *filtro_depto_hist
    ).count()
    entregues = entregues_ativas + entregues_historico

    # Risco Legal: Tarefas não entregues com vencimento legal ou interno vencidos
    filtro_atrasadas_base = [
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status.notin_(['ENTREGUE'])
    ] + filtro_depto + filtro_periodo

    atrasadas_legal = db.query(models.Tarefa).filter(
        *filtro_atrasadas_base,
        models.Tarefa.vencimento_legal < hoje
    ).count()

    atrasadas_interno = db.query(models.Tarefa).filter(
        *filtro_atrasadas_base,
        models.Tarefa.vencimento < hoje,
        or_(
            models.Tarefa.vencimento_legal >= hoje,
            models.Tarefa.vencimento_legal == None
        )
    ).count()

    atrasadas = atrasadas_legal + atrasadas_interno

    # --- Desempenho e Ranking (Ativas + Histórico do Período) ---
    filtro_desempenho_ativa = [models.Tarefa.tenant_id == current_user.tenant_id] + filtro_periodo
        
    stmt1 = select(
        models.Tarefa.tenant_id,
        models.Tarefa.departamento,
        models.Tarefa.responsavel,
        models.Tarefa.status,
        models.Tarefa.id
    ).where(*filtro_desempenho_ativa)
    
    filtro_desempenho_hist = [models.HistoricoTarefa.tenant_id == current_user.tenant_id] + filtro_periodo_hist
        
    stmt2 = select(
        models.HistoricoTarefa.tenant_id,
        models.HistoricoTarefa.departamento,
        models.HistoricoTarefa.responsavel,
        models.HistoricoTarefa.status,
        models.HistoricoTarefa.id
    ).where(*filtro_desempenho_hist)
    
    subq = union_all(stmt1, stmt2).subquery()
    
    # Desempenho Setorial
    setores_raw = db.query(
        subq.c.departamento,
        func.count(subq.c.id).label('total'),
        func.sum(case((subq.c.status == 'ENTREGUE', 1), else_=0)).label('entregues')
    ).group_by(subq.c.departamento).all()
    
    desempenho_setorial = []
    for s in setores_raw:
        if not s.departamento:
            continue
        total_setor = s.total or 0
        entregues_setor = s.entregues or 0
        percentual = int((entregues_setor / total_setor * 100)) if total_setor > 0 else 0
        desempenho_setorial.append({
            "departamento": s.departamento,
            "total": total_setor,
            "entregues": entregues_setor,
            "percentual": percentual
        })
    desempenho_setorial.sort(key=lambda x: x['departamento'])

    # Ranking Equipe
    ranking_raw = db.query(
        subq.c.responsavel,
        subq.c.departamento,
        func.count(subq.c.id).label('total'),
        func.sum(case((subq.c.status == 'ENTREGUE', 1), else_=0)).label('entregues')
    ).group_by(subq.c.responsavel, subq.c.departamento).all()

    equipes_db = db.query(models.Equipe).filter(models.Equipe.tenant_id == current_user.tenant_id).all()
    email_to_equipe = {}
    dep_to_equipe = {}
    for eq in equipes_db:
        if eq.departamento not in dep_to_equipe:
            dep_to_equipe[eq.departamento] = eq.nome
        for m in eq.membros:
            if m.usuario and m.usuario.email:
                email_to_equipe[m.usuario.email.lower()] = eq.nome

    ranking_equipe_dict = {}
    for r in ranking_raw:
        if not r.responsavel:
            continue
        total_resp = r.total or 0
        entregues_resp = r.entregues or 0
        if total_resp == 0:
            continue
        
        primeiro_email = r.responsavel.split(',')[0].strip().lower()
        team_name = None
        if primeiro_email in email_to_equipe:
            team_name = email_to_equipe[primeiro_email]
        elif r.departamento in dep_to_equipe:
            team_name = dep_to_equipe[r.departamento]
        else:
            team_name = r.responsavel.split('@')[0].capitalize()

        if team_name not in ranking_equipe_dict:
            ranking_equipe_dict[team_name] = {"total": 0, "entregues": 0}
        
        ranking_equipe_dict[team_name]["total"] += total_resp
        ranking_equipe_dict[team_name]["entregues"] += entregues_resp

    ranking_equipe = []
    for team, data in ranking_equipe_dict.items():
        percentual = int((data["entregues"] / data["total"] * 100)) if data["total"] > 0 else 0
        ranking_equipe.append({
            "responsavel": team,
            "total": data["total"],
            "entregues": data["entregues"],
            "percentual": percentual
        })
    ranking_equipe.sort(key=lambda x: x['responsavel'])

    return templates.TemplateResponse(request=request, name="base.html", context={
        "request": request,
        "user": current_user,
        "chatwoot_token": getattr(request.state, "chatwoot_token", ""),
        "chatwoot_base_url": getattr(request.state, "chatwoot_base_url", ""),
        "pendentes": pendentes,
        "entregues": entregues,
        "atrasadas": atrasadas,
        "atrasadas_legal": atrasadas_legal,
        "atrasadas_interno": atrasadas_interno,
        "desempenho_setorial": desempenho_setorial,
        "ranking_equipe": ranking_equipe,
        "departamentos": departamentos_lista,
        "departamento_selecionado": departamento or 'TODOS',
        "periodos": periodos,
        "periodo_selecionado": periodo_selecionado,
        "tipo_pesquisa_selecionado": tipo_pesquisa
    })


@router.get("/api/badges")
async def get_badges(db: Session = Depends(get_db), current_user: models.Usuario = Depends(require_login)):
    """Retorna contadores em tempo real para badges da interface."""
    revisoes = db.query(models.Tarefa).filter(
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status == 'REVISAO'
    ).count()

    solicitacoes = db.query(models.Solicitacao).filter(
        models.Solicitacao.tenant_id == current_user.tenant_id,
        models.Solicitacao.status == 'PENDENTE'
    ).count()

    protocolos = db.query(models.Protocolo).filter(
        models.Protocolo.tenant_id == current_user.tenant_id,
        models.Protocolo.conf_recto == None,
        models.Protocolo.status_envio == 'ENVIADO',
        models.Protocolo.acao.ilike('%ENVIAR%'),
        or_(
            models.Protocolo.link_arquivo == None,
            not_(models.Protocolo.link_arquivo.startswith('SEM_ENVIO:'))
        )
    ).count()

    agora = agora_br()
    limite_online = agora - timedelta(seconds=90)
    hoje = agora.date()
    online_count = db.query(models.FrequenciaAcesso).filter(
        models.FrequenciaAcesso.tenant_id == current_user.tenant_id,
        models.FrequenciaAcesso.data == hoje,
        models.FrequenciaAcesso.atualizado_em >= limite_online
    ).count()

    from app.services.comunicacao_service import contar_pendencias_usuario
    pendencias_comunicacao = contar_pendencias_usuario(db, current_user.tenant_id, current_user.id)

    return {
        "revisoes": revisoes,
        "solicitacoes": solicitacoes,
        "protocolos": protocolos,
        "equipe": online_count,
        "comunicacoes": pendencias_comunicacao
    }


@router.get("/htmx-test", response_class=HTMLResponse)
async def htmx_test(request: Request):
    """Endpoint de teste de conectividade HTMX."""
    return "<p class='text-green-600 font-bold'>Requisição HTMX funcionou com sucesso!</p>"


@router.get("/atendimento", response_class=HTMLResponse)
async def atendimento_view(request: Request, current_user: models.Usuario = Depends(require_login)):
    """Tela de atendimento do Chatwoot integrado."""
    chatwoot_url = getattr(request.state, "chatwoot_base_url", "https://chat.janiopontes.com.br")
    return templates.TemplateResponse(request, "atendimento.html", {
        "request": request,
        "user": current_user,
        "chatwoot_url": chatwoot_url
    })


@router.get("/atendimento/metricas", response_class=HTMLResponse)
async def atendimento_metricas_view(request: Request, current_user: models.Usuario = Depends(require_login)):
    """Dashboard de métricas e analytics de atendimento."""
    return templates.TemplateResponse(request, "central_atendimento/metricas_dashboard.html", {
        "request": request,
        "user": current_user
    })


@router.get("/atendimento/dicionario", response_class=HTMLResponse)
async def atendimento_dicionario_view(request: Request, current_user: models.Usuario = Depends(require_login)):
    """Dicionário de palavras-chave da triagem com IA."""
    return templates.TemplateResponse(request, "central_atendimento/dicionario.html", {
        "request": request,
        "user": current_user
    })


@router.get("/chatwoot-sso")
async def chatwoot_sso(request: Request, current_user: models.Usuario = Depends(require_login)):
    """Tenta autenticar o agente automaticamente no Chatwoot via Platform API."""
    from app.core.chatwoot_service import chatwoot_service
    from app.core.config import settings
    
    fallback_url = f"{settings.CHATWOOT_BASE_URL.rstrip('/')}/app/login"
    agent_id = await chatwoot_service.get_agent_by_email(current_user.email)
    if not agent_id:
        return RedirectResponse(url=fallback_url)
        
    sso_url = await chatwoot_service.get_sso_url(agent_id)
    if not sso_url:
        return RedirectResponse(url=fallback_url)
        
    return RedirectResponse(url=sso_url)
