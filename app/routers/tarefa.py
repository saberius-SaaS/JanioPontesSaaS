from typing import List
from fastapi import APIRouter, Depends, Request, Form, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import logging

from app import models
from app.database import get_db
from app.api.deps import require_login

# ==============================================================================
# FACADE & REEXPORTAÇÕES DE RETROCOMPATIBILIDADE
# ==============================================================================
from app.services.tarefa_notificacao_service import (
    gerar_protocolo,
    obter_email_cliente,
    registrar_protocolo,
    enviar_notificacao_entrega,
    notificar_cliente_canal,
    simular_roteamento_destinatario
)
from app.services.justificativa_service import (
    obter_dados_revisoes,
    executar_aprovacao_revisao,
    executar_rejeicao_revisao
)
from app.services.tarefa_service import (
    processar_workflow,
    verificar_entrega_atrasada,
    obter_dados_painel_tarefas,
    pesquisar_tarefas_db,
    criar_tarefa_avulsa_db,
    editar_tarefa_avulsa_db,
    executar_baixa_admin,
    executar_finalizacao_tarefa
)

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
logger = logging.getLogger(__name__)


# ==============================================================================
# ENDPOINTS HTTP
# ==============================================================================

@router.get("/tarefas/simular-roteamento", response_class=JSONResponse)
async def simular_roteamento(
    request: Request,
    cliente: str = "",
    departamento: str = "",
    obrigacao: str = "",
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Simula o roteamento de email sem enviar nada. Retorna o email que seria usado."""
    resultado = simular_roteamento_destinatario(
        db, current_user.tenant_id, cliente, departamento=departamento, obrigacao=obrigacao
    )
    return JSONResponse(content=resultado)


@router.get("/revisoes", response_class=HTMLResponse)
async def list_revisoes(
    request: Request,
    q: str = "",
    db: Session = Depends(get_db), 
    current_user: models.Usuario = Depends(require_login)
):
    """Página de auditoria e validação de tarefas em revisão."""
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return RedirectResponse(url="/", status_code=303)
        
    dados = obter_dados_revisoes(db, current_user, q=q)
    
    return templates.TemplateResponse(request=request, name="revisoes.html", context={
        "request": request,
        "user": current_user,
        "revisoes": dados["revisoes"],
        "validadas": dados["validadas"],
        "q": q,
        "chatwoot_token": getattr(request.state, "chatwoot_token", ""),
        "chatwoot_base_url": getattr(request.state, "chatwoot_base_url", "")
    })


@router.get("/tarefas", response_class=HTMLResponse)
async def list_tarefas(
    request: Request, 
    db: Session = Depends(get_db), 
    current_user: models.Usuario = Depends(require_login)
):
    """Página principal de listagem e controle de tarefas operacionais."""
    dados = obter_dados_painel_tarefas(db, current_user)
    
    return templates.TemplateResponse(request=request, name="tarefas.html", context={
        "request": request,
        "user": current_user,
        "tarefas": dados["tarefas"],
        "clientes": dados["clientes"],
        "usuarios": dados["usuarios"],
        "equipes": dados["equipes"],
        "tipos_avulsa": dados["tipos_avulsa"],
        "departamentos": dados["departamentos"],
        "chatwoot_token": getattr(request.state, "chatwoot_token", ""),
        "chatwoot_base_url": getattr(request.state, "chatwoot_base_url", "")
    })


@router.get("/tarefas/pesquisa", response_class=HTMLResponse)
async def pesquisa_tarefas(
    request: Request, 
    q: str = "", 
    db: Session = Depends(get_db), 
    current_user: models.Usuario = Depends(require_login)
):
    """Busca dinâmica de tarefas pendentes e atrasadas (HTMX)."""
    tarefas = pesquisar_tarefas_db(db, current_user, q=q)
    return templates.TemplateResponse(request=request, name="partials/tarefas_list.html", context={
        "request": request,
        "tarefas": tarefas,
        "user": current_user
    })


@router.post("/tarefas", response_class=HTMLResponse)
async def create_tarefa_avulsa(
    request: Request,
    cliente: str = Form(...),
    obrigacao: str = Form(...),
    vencimento: str = Form(...),
    departamento: str = Form("AVULSA"),
    responsavel: str = Form(...),
    complemento: str = Form(""),
    acao: str = Form("ENVIAR"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Criação manual de uma tarefa avulsa."""
    try:
        criar_tarefa_avulsa_db(
            db, current_user, cliente=cliente, obrigacao=obrigacao, vencimento=vencimento,
            departamento=departamento, responsavel=responsavel, complemento=complemento, acao=acao
        )
    except Exception as e:
        logger.error(f"[TAREFA_AVULSA] Erro ao gravar tarefa avulsa no banco: {e}")
        return RedirectResponse(url="/tarefas?erro=1", status_code=303)
    return RedirectResponse(url="/tarefas?sucesso=1", status_code=303)


@router.post("/tarefas/{tarefa_id}/baixa-admin", response_class=JSONResponse)
async def baixa_admin(
    tarefa_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Baixa administrativa — ADMIN/MASTER finaliza tarefa sem qualquer ação adicional."""
    resultado = executar_baixa_admin(db, current_user, tarefa_id)
    return JSONResponse(content=resultado)


@router.post("/tarefas/{tarefa_id}/finalizar", response_class=JSONResponse)
async def finalizar_tarefa(
    request: Request,
    tarefa_id: str,
    arquivos: List[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Motor de Ação principal — processa a finalização da tarefa conforme tipo de ação."""
    form = await request.form()
    form_data = {
        "justificativa": form.get("justificativa", ""),
        "mensagem_comunicar": form.get("mensagem_comunicar", "")
    }
    
    lista_arquivos = form.getlist("arquivos") if "arquivos" in form else (arquivos or [])
    resultado = await executar_finalizacao_tarefa(db, current_user, tarefa_id, form_data, lista_arquivos)
    return JSONResponse(content=resultado)


@router.post("/tarefas/{tarefa_id}/aprovar", response_class=HTMLResponse)
async def aprovar_revisao(
    request: Request,
    tarefa_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Aprovação de tarefa em revisão."""
    form = await request.form()
    notas_validacao = form.get("notas_validacao", "").strip() or None
    await executar_aprovacao_revisao(db, current_user, tarefa_id, notas_validacao)
    return RedirectResponse(url="/revisoes", status_code=303)


@router.post("/tarefas/{tarefa_id}/rejeitar", response_class=HTMLResponse)
async def rejeitar_revisao(
    request: Request,
    tarefa_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Rejeição de tarefa em revisão."""
    form = await request.form()
    notas_validacao = form.get("notas_validacao", "").strip() or None
    executar_rejeicao_revisao(db, current_user, tarefa_id, notas_validacao)
    return RedirectResponse(url="/revisoes", status_code=303)


@router.post("/tarefas/{tarefa_id}/editar-avulsa", response_class=JSONResponse)
async def editar_tarefa_avulsa(
    request: Request,
    tarefa_id: str,
    cliente: str = Form(...),
    obrigacao: str = Form(...),
    mes_ano: str = Form(...),
    vencimento: str = Form(""),
    vencimento_legal: str = Form(""),
    departamento: str = Form(...),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Edição de parâmetros cadastrais de uma tarefa avulsa."""
    resultado = editar_tarefa_avulsa_db(
        db, current_user, tarefa_id=tarefa_id, cliente=cliente, obrigacao=obrigacao,
        mes_ano=mes_ano, vencimento=vencimento, vencimento_legal=vencimento_legal, departamento=departamento
    )
    status_code = resultado.pop("status_code", 200)
    return JSONResponse(content=resultado, status_code=status_code)
