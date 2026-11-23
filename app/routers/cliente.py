from fastapi import APIRouter, Depends, Request, Form, Query, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List
import datetime

from app import models
from app.database import get_db
from app.api.deps import require_admin
from app.services.cliente_service import (
    sanitizar_cnpj,
    sanitizar_responsavel,
    validar_e_sanitizar_emails,
    filtro_formatar_cnpj,
    gerar_chave_aleatoria,
    gerar_e_enviar_chaves_portal,
    montar_panorama_cliente,
)

# Facade re-exports for retrocompatibility
__all__ = [
    "router",
    "sanitizar_cnpj",
    "sanitizar_responsavel",
    "validar_e_sanitizar_emails",
    "gerar_chave_aleatoria",
]

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
templates.env.filters["cnpj"] = filtro_formatar_cnpj

PAGE_SIZE = 1000


@router.get("/clientes", response_class=HTMLResponse)
async def list_clientes_page(
    request: Request,
    page: int = Query(1, ge=1),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    offset = (page - 1) * PAGE_SIZE
    total = db.query(models.Cliente).count()
    clientes = db.query(models.Cliente).order_by(models.Cliente.cliente).offset(offset).limit(PAGE_SIZE).all()
    total_pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
    perfis = db.query(models.Perfil).filter(models.Perfil.status == "ATIVO").order_by(models.Perfil.nome).all()
    equipes = db.query(models.Equipe).filter(
        models.Equipe.tenant_id == current_user.tenant_id
    ).order_by(models.Equipe.departamento, models.Equipe.nome).all()

    obrigacoes = db.query(models.RegraObrigacao.obrigacao).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).distinct().order_by(models.RegraObrigacao.obrigacao).all()
    lista_obrigacoes = [o[0] for o in obrigacoes if o[0]]

    return templates.TemplateResponse(request, "clientes.html", {
        "clientes": clientes,
        "perfis": perfis,
        "equipes": equipes,
        "obrigacoes": lista_obrigacoes,
        "page": page,
        "total_pages": total_pages,
        "total": total,
        "user": current_user
    })


@router.get("/clientes/search", response_class=HTMLResponse)
async def search_clientes(
    request: Request,
    q: str = "",
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    query = db.query(models.Cliente)
    if q:
        termos = [t.strip() for t in q.split() if t.strip()]
        for termo in termos:
            search_term = f"%{termo}%"
            query = query.filter(
                models.Cliente.cliente.ilike(search_term)
                | models.Cliente.cnpj.ilike(search_term)
                | models.Cliente.email.ilike(search_term)
            )
    clientes = query.order_by(models.Cliente.cliente).limit(PAGE_SIZE).all()
    return templates.TemplateResponse(request, "partials/clientes_table.html", {"clientes": clientes})


@router.post("/clientes", response_class=HTMLResponse)
async def create_cliente(
    request: Request,
    cliente: str = Form(...),
    cnpj: str = Form(None),
    responsavel: str = Form(None),
    email: str = Form(None),
    telefone: str = Form(None),
    regime: str = Form(None),
    nome_fantasia: str = Form(None),
    fiscal: str = Form(None),
    contabil: str = Form(None),
    pessoal: str = Form(None),
    societario: str = Form(None),
    excecoes: str = Form(None),
    pasta_drive: str = Form(None),
    nivel: int = Form(1),
    perfis_ativos: List[str] = Form(default=[]),
    email_fiscal: str = Form(None),
    email_contabil: str = Form(None),
    email_pessoal: str = Form(None),
    email_societario: str = Form(None),
    email_acesso_sensivel: str = Form(None),
    regras_roteamento: str = Form(None),
    data_entrada: str = Form(None),
    canal_entrega: str = Form("EMAIL"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    cnpj = sanitizar_cnpj(cnpj)

    if cnpj:
        existente = db.query(models.Cliente).filter(models.Cliente.cnpj == cnpj).first()
        if existente:
            clientes = db.query(models.Cliente).order_by(models.Cliente.cliente).limit(PAGE_SIZE).all()
            return templates.TemplateResponse(request, "partials/clientes_table.html", {
                "clientes": clientes,
                "erro": f"CNPJ {cnpj} já cadastrado para {existente.cliente}"
            })

    try:
        email = validar_e_sanitizar_emails(email)
        email_fiscal = validar_e_sanitizar_emails(email_fiscal)
        email_contabil = validar_e_sanitizar_emails(email_contabil)
        email_pessoal = validar_e_sanitizar_emails(email_pessoal)
        email_societario = validar_e_sanitizar_emails(email_societario)
        email_acesso_sensivel = validar_e_sanitizar_emails(email_acesso_sensivel)
        responsavel = sanitizar_responsavel(responsavel)
    except ValueError as e:
        clientes = db.query(models.Cliente).order_by(models.Cliente.cliente).limit(PAGE_SIZE).all()
        return templates.TemplateResponse(request, "partials/clientes_table.html", {
            "clientes": clientes,
            "erro": str(e)
        })

    dt_entrada = datetime.date.today()
    if data_entrada:
        try:
            dt_entrada = datetime.datetime.strptime(data_entrada, '%Y-%m-%d').date()
        except ValueError:
            pass

    novo_cliente = models.Cliente(
        tenant_id=current_user.tenant_id,
        cliente=cliente,
        cnpj=cnpj,
        responsavel=responsavel,
        email=email,
        telefone=telefone,
        regime=regime,
        nome_fantasia=nome_fantasia,
        fiscal=fiscal,
        contabil=contabil,
        pessoal=pessoal,
        societario=societario,
        excecoes=excecoes,
        pasta_drive=pasta_drive,
        nivel=nivel,
        perfis_ativos=", ".join(perfis_ativos) if perfis_ativos else "",
        email_fiscal=email_fiscal,
        email_contabil=email_contabil,
        email_pessoal=email_pessoal,
        email_societario=email_societario,
        email_acesso_sensivel=email_acesso_sensivel,
        regras_roteamento=regras_roteamento,
        data_entrada=dt_entrada,
        canal_entrega=canal_entrega
    )
    db.add(novo_cliente)
    db.commit()

    clientes = db.query(models.Cliente).order_by(models.Cliente.cliente).limit(PAGE_SIZE).all()
    return templates.TemplateResponse(request, "partials/clientes_table.html", {"clientes": clientes})


@router.put("/clientes/{cliente_id}", response_class=HTMLResponse)
async def update_cliente(
    request: Request,
    cliente_id: UUID,
    cliente: str = Form(...),
    cnpj: str = Form(None),
    responsavel: str = Form(None),
    email: str = Form(None),
    telefone: str = Form(None),
    regime: str = Form(None),
    nome_fantasia: str = Form(None),
    fiscal: str = Form(None),
    contabil: str = Form(None),
    pessoal: str = Form(None),
    societario: str = Form(None),
    excecoes: str = Form(None),
    pasta_drive: str = Form(None),
    nivel: int = Form(1),
    perfis_ativos: List[str] = Form(default=[]),
    email_fiscal: str = Form(None),
    email_contabil: str = Form(None),
    email_pessoal: str = Form(None),
    email_societario: str = Form(None),
    email_acesso_sensivel: str = Form(None),
    regras_roteamento: str = Form(None),
    data_entrada: str = Form(None),
    status: str = Form("ATIVO"),
    canal_entrega: str = Form("EMAIL"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    cnpj = sanitizar_cnpj(cnpj)

    obj = db.query(models.Cliente).filter(models.Cliente.id == cliente_id).first()
    if not obj:
        return HTMLResponse("<p class='text-red-500'>Cliente não encontrado.</p>", status_code=404)

    try:
        email = validar_e_sanitizar_emails(email)
        email_fiscal = validar_e_sanitizar_emails(email_fiscal)
        email_contabil = validar_e_sanitizar_emails(email_contabil)
        email_pessoal = validar_e_sanitizar_emails(email_pessoal)
        email_societario = validar_e_sanitizar_emails(email_societario)
        email_acesso_sensivel = validar_e_sanitizar_emails(email_acesso_sensivel)
        responsavel = sanitizar_responsavel(responsavel)
    except ValueError as e:
        clientes = db.query(models.Cliente).order_by(models.Cliente.cliente).limit(PAGE_SIZE).all()
        return templates.TemplateResponse(request, "partials/clientes_table.html", {
            "clientes": clientes,
            "erro": str(e)
        })

    obj.cliente = cliente
    obj.cnpj = cnpj
    obj.responsavel = responsavel
    obj.email = email
    obj.telefone = telefone
    obj.regime = regime
    obj.nome_fantasia = nome_fantasia
    obj.fiscal = fiscal
    obj.contabil = contabil
    obj.pessoal = pessoal
    obj.societario = societario
    obj.excecoes = excecoes
    obj.pasta_drive = pasta_drive
    obj.nivel = nivel
    obj.perfis_ativos = ", ".join(perfis_ativos) if perfis_ativos else ""
    obj.email_fiscal = email_fiscal
    obj.email_contabil = email_contabil
    obj.email_pessoal = email_pessoal
    obj.email_societario = email_societario
    obj.email_acesso_sensivel = email_acesso_sensivel
    obj.regras_roteamento = regras_roteamento
    obj.status = status
    obj.canal_entrega = canal_entrega

    # Sincroniza equipes responsáveis nas tarefas pendentes e atrasadas
    dept_map = {
        'FISCAL': fiscal,
        'CONTABIL': contabil,
        'PESSOAL': pessoal,
        'SOCIETARIO': societario
    }
    for dept, eq_nome in dept_map.items():
        if eq_nome:
            db.query(models.Tarefa).filter(
                models.Tarefa.cliente_id == obj.id,
                models.Tarefa.tenant_id == current_user.tenant_id,
                models.Tarefa.status.in_(['PENDENTE', 'ATRASADO']),
                models.Tarefa.departamento.ilike(f"%{dept}%")
            ).update({"responsavel": eq_nome}, synchronize_session=False)

    if status == "INATIVO":
        db.query(models.Tarefa).filter(
            models.Tarefa.cliente_id == obj.id,
            models.Tarefa.tenant_id == current_user.tenant_id,
            models.Tarefa.status != 'ENTREGUE'
        ).delete(synchronize_session=False)

    if data_entrada:
        try:
            obj.data_entrada = datetime.datetime.strptime(data_entrada, '%Y-%m-%d').date()
        except ValueError:
            pass
    db.commit()

    clientes = db.query(models.Cliente).order_by(models.Cliente.cliente).limit(PAGE_SIZE).all()
    return templates.TemplateResponse(request, "partials/clientes_table.html", {"clientes": clientes})


@router.delete("/clientes/{cliente_id}", response_class=HTMLResponse)
async def delete_cliente(
    request: Request,
    cliente_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    obj = db.query(models.Cliente).filter(models.Cliente.id == cliente_id).first()
    if obj:
        obj.status = "INATIVO"
        db.query(models.Tarefa).filter(
            models.Tarefa.cliente_id == obj.id,
            models.Tarefa.tenant_id == current_user.tenant_id,
            models.Tarefa.status != 'ENTREGUE'
        ).delete(synchronize_session=False)
        db.commit()

    clientes = db.query(models.Cliente).order_by(models.Cliente.cliente).limit(PAGE_SIZE).all()
    return templates.TemplateResponse(request, "partials/clientes_table.html", {"clientes": clientes})


@router.post("/api/clientes/{cliente_id}/gerar-chave-portal")
async def gerar_chave_portal(
    cliente_id: UUID,
    forcar_todos: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    cliente_obj = db.query(models.Cliente).filter(models.Cliente.id == cliente_id).first()
    if not cliente_obj:
        raise HTTPException(status_code=404, detail="Cliente nao encontrado")
    return await gerar_e_enviar_chaves_portal(db, cliente_obj, forcar_todos)


@router.get("/api/clientes/{cliente_id}/panorama")
async def get_cliente_panorama(
    cliente_id: UUID,
    dias: int = Query(30, ge=0),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    result = montar_panorama_cliente(db, cliente_id, dias)
    if result is None:
        raise HTTPException(status_code=404, detail="Cliente nao encontrado")
    return result
