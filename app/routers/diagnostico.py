import logging
from uuid import UUID
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app import models
from app.database import get_db
from app.api.deps import require_login
from app.core.timezone import agora_br
from app.core.task_engine import normalize, verify_tag_match

logger = logging.getLogger(__name__)
router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/ferramentas/diagnostico", response_class=HTMLResponse)
async def diagnostico_page(
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return RedirectResponse(url="/", status_code=303)

    clientes = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id,
        models.Cliente.status == 'ATIVO'
    ).order_by(models.Cliente.cliente).all()

    perfis = db.query(models.Perfil).filter(
        models.Perfil.tenant_id == current_user.tenant_id,
        models.Perfil.status == 'ATIVO'
    ).order_by(models.Perfil.nome).all()

    regras = db.query(models.RegraObrigacao).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).order_by(models.RegraObrigacao.obrigacao).all()

    # Todos os regimes únicos presentes nos clientes
    regimes = sorted({c.regime for c in clientes if c.regime})

    return templates.TemplateResponse(request=request, name="diagnostico.html", context={
        "request": request,
        "user": current_user,
        "clientes": clientes,
        "perfis": perfis,
        "regras": regras,
        "regimes": regimes,
        "datetime": datetime
    })


@router.get("/ferramentas/diagnostico/cliente/{cliente_id}", response_class=HTMLResponse)
async def diagnostico_cliente(
    request: Request,
    cliente_id: UUID,
    mes_ref: str = None,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return HTMLResponse("Acesso negado", status_code=403)

    cli = db.query(models.Cliente).filter(
        models.Cliente.id == cliente_id,
        models.Cliente.tenant_id == current_user.tenant_id
    ).first()

    if not cli:
        return HTMLResponse("Cliente não encontrado", status_code=404)

    if not mes_ref:
        mes_ref = agora_br().strftime("%m/%Y")

    # Todas as regras ativas
    regras = db.query(models.RegraObrigacao).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).order_by(models.RegraObrigacao.obrigacao).all()

    # Analisar quais regras se aplicam
    excecoes_lista = [x.strip().upper() for x in (cli.excecoes or "").split(",") if x.strip()]
    perfis_cli = [p.strip().upper() for p in (cli.perfis_ativos or "").split(",") if p.strip()]

    regras_analise = []
    for reg in regras:
        obrig_norm = normalize(reg.obrigacao)
        possui_tag = verify_tag_match(cli.perfis_ativos, reg.grupo_regra)
        eh_excecao = obrig_norm in excecoes_lista
        regime_bate = (normalize(reg.regime) == "TODOS" or normalize(reg.regime) == normalize(cli.regime))
        
        meses_str = str(reg.meses or "")
        mes_bate = True
        if meses_str.strip():
            try:
                mes_atual = int(mes_ref.split("/")[0])
                meses_arr = [int(m.strip()) for m in meses_str.split(',') if m.strip()]
                mes_bate = mes_atual in meses_arr
            except Exception:
                pass

        se_aplica = possui_tag and not eh_excecao and regime_bate and mes_bate

        motivo = []
        if not possui_tag:
            motivo.append(f"Perfil não corresponde (Regra exige: {reg.grupo_regra})")
        if eh_excecao:
            motivo.append("Marcado como exceção no cadastro do cliente")
        if not regime_bate:
            motivo.append(f"Regime incompatível (Regra exige: {reg.regime})")
        if not mes_bate:
            motivo.append(f"Não aplicável ao mês (Regra meses: {reg.meses})")

        regras_analise.append({
            "regra": reg,
            "se_aplica": se_aplica,
            "motivos": " / ".join(motivo) if motivo else "Atende a todos os critérios"
        })

    # Tarefas reais geradas para este cliente no mês de referência
    tarefas = db.query(models.Tarefa).filter(
        models.Tarefa.cliente_id == cli.id,
        models.Tarefa.mes_ano == mes_ref,
        models.Tarefa.tenant_id == current_user.tenant_id
    ).all()
    tarefas.sort(key=lambda t: t.obrigacao or "")

    todos_perfis = db.query(models.Perfil).filter(
        models.Perfil.tenant_id == current_user.tenant_id,
        models.Perfil.status == 'ATIVO'
    ).order_by(models.Perfil.nome).all()

    # Todas as regras ativas de obrigações para a lista de exceções
    opcoes_excecoes = sorted(list({r.obrigacao for r in regras}))

    return templates.TemplateResponse(request=request, name="partials/diagnostico_cliente_resultado.html", context={
        "cli": cli,
        "regras_analise": regras_analise,
        "tarefas": tarefas,
        "mes_ref": mes_ref,
        "todos_perfis": todos_perfis,
        "opcoes_excecoes": opcoes_excecoes,
        "perfis_cli": perfis_cli
    })


@router.post("/ferramentas/diagnostico/cliente/{cliente_id}/salvar", response_class=HTMLResponse)
async def salvar_diagnostico_cliente(
    request: Request,
    cliente_id: UUID,
    regime: str = Form(None),
    perfis_ativos: list[str] = Form([]),
    excecoes: list[str] = Form([]),
    mes_ref: str = Form(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return HTMLResponse("Acesso negado", status_code=403)

    cli = db.query(models.Cliente).filter(
        models.Cliente.id == cliente_id,
        models.Cliente.tenant_id == current_user.tenant_id
    ).first()

    if not cli:
        return HTMLResponse("Cliente não encontrado", status_code=404)

    cli.regime = regime
    cli.perfis_ativos = ",".join(perfis_ativos) if perfis_ativos else None
    cli.excecoes = ",".join(excecoes) if excecoes else None
    db.commit()

    # Redireciona via HTMX chamando a rota GET para renderizar com os novos dados
    response = HTMLResponse()
    response.headers["HX-Trigger"] = "configuracaoClienteSalva"
    response.headers["HX-Redirect"] = f"/ferramentas/diagnostico?cliente_id={cliente_id}&mes_ref={mes_ref or ''}"
    return await diagnostico_cliente(request=request, cliente_id=cliente_id, mes_ref=mes_ref, db=db, current_user=current_user)


@router.get("/ferramentas/diagnostico/perfil/{perfil_nome}", response_class=HTMLResponse)
async def diagnostico_perfil(
    request: Request,
    perfil_nome: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return HTMLResponse("Acesso negado", status_code=403)

    # Buscar regras que estão vinculadas a esse perfil
    regras = db.query(models.RegraObrigacao).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).order_by(models.RegraObrigacao.obrigacao).all()

    regras_vinculadas = []
    regras_outras = []
    for r in regras:
        if verify_tag_match(perfil_nome, r.grupo_regra):
            regras_vinculadas.append(r)
        else:
            regras_outras.append(r)

    # Clientes com esse perfil ativo
    clientes = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id,
        models.Cliente.status == 'ATIVO'
    ).order_by(models.Cliente.cliente).all()

    clientes_vinculados = []
    clientes_outros = []
    for c in clientes:
        if verify_tag_match(c.perfis_ativos, perfil_nome):
            clientes_vinculados.append(c)
        else:
            clientes_outros.append(c)

    return templates.TemplateResponse(request=request, name="partials/diagnostico_perfil_resultado.html", context={
        "perfil_nome": perfil_nome,
        "regras_vinculadas": regras_vinculadas,
        "regras_outras": regras_outras,
        "clientes_vinculados": clientes_vinculados,
        "clientes_outros": clientes_outros
    })


@router.post("/ferramentas/diagnostico/perfil/salvar", response_class=HTMLResponse)
async def salvar_diagnostico_perfil(
    request: Request,
    perfil_nome: str = Form(...),
    regras_ids: list[UUID] = Form([]),
    clientes_ids: list[UUID] = Form([]),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return HTMLResponse("Acesso negado", status_code=403)

    regras = db.query(models.RegraObrigacao).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).all()

    for r in regras:
        tags = [t.strip() for t in (r.grupo_regra or "").split(",") if t.strip()]
        contem = any(normalize(t) == normalize(perfil_nome) for t in tags)
        deve_conter = r.id in regras_ids

        if deve_conter and not contem:
            tags.append(perfil_nome)
            r.grupo_regra = ",".join(tags)
        elif not deve_conter and contem:
            tags = [t for t in tags if normalize(t) != normalize(perfil_nome)]
            r.grupo_regra = ",".join(tags) if tags else None

    clientes = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id,
        models.Cliente.status == 'ATIVO'
    ).all()

    for c in clientes:
        tags = [t.strip() for t in (c.perfis_ativos or "").split(",") if t.strip()]
        contem = any(normalize(t) == normalize(perfil_nome) for t in tags)
        deve_conter = c.id in clientes_ids

        if deve_conter and not contem:
            tags.append(perfil_nome)
            c.perfis_ativos = ",".join(tags)
        elif not deve_conter and contem:
            tags = [t for t in tags if normalize(t) != normalize(perfil_nome)]
            c.perfis_ativos = ",".join(tags) if tags else None

    db.commit()

    return await diagnostico_perfil(request=request, perfil_nome=perfil_nome, db=db, current_user=current_user)
