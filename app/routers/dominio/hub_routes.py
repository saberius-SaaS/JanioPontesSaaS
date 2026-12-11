"""
Rotas administrativas do Hub Domínio & Auditoria no SaaS.
"""
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import require_login
from app.core.timezone import formatar_brasilia
from app.database import get_db
from app.models.cliente import Cliente
from app.models.dominio import (
    DominioAgente,
    DominioComando,
    DominioEmpresaVinculo,
    DominioSyncLote,
)
from app.models.usuario import Usuario
from app.schemas.dominio import AgenteCreateRequest, ComandoCreateRequest, VinculoCreateRequest
from app.services.dominio import enfileirar_comando, vincular_empresa_manual

templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia

router = APIRouter(tags=["Dominio Hub"])


def _require_gestor(user: Usuario) -> None:
    if user.nivel not in ("ADMIN", "MASTER", "GERENTE"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso restrito à gestão.")


@router.get("/dominio-hub", response_class=HTMLResponse)
async def pagina_dominio_hub(
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    if current_user.nivel not in ("ADMIN", "MASTER", "GERENTE"):
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)

    tid = current_user.tenant_id
    agentes = db.execute(
        select(DominioAgente).where(DominioAgente.tenant_id == tid).order_by(DominioAgente.criado_em.desc())
    ).scalars().all()
    lotes = db.execute(
        select(DominioSyncLote).where(DominioSyncLote.tenant_id == tid).order_by(desc(DominioSyncLote.criado_em)).limit(30)
    ).scalars().all()
    vinculos = db.execute(
        select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tid).order_by(DominioEmpresaVinculo.codi_emp.asc())
    ).scalars().all()
    clientes = db.execute(
        select(Cliente).where(Cliente.tenant_id == tid, Cliente.status == "ATIVO").order_by(Cliente.cliente.asc())
    ).scalars().all()
    comandos = db.execute(
        select(DominioComando).where(DominioComando.tenant_id == tid).order_by(desc(DominioComando.criado_em)).limit(20)
    ).scalars().all()

    return templates.TemplateResponse(
        "dominio_hub.html",
        {
            "request": request,
            "user": current_user,
            "agentes": agentes,
            "lotes": lotes,
            "vinculos": vinculos,
            "clientes": clientes,
            "comandos": comandos,
        },
    )


@router.post("/api/v1/dominio/hub/agentes")
async def criar_agente(
    payload: AgenteCreateRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_gestor(current_user)
    agente = DominioAgente(
        tenant_id=current_user.tenant_id,
        nome=payload.nome,
        hostname=payload.hostname,
        secret_id=payload.secret_id or "DOMINIO_AGENT_HMAC_SECRET",
        status="OFFLINE",
    )
    db.add(agente)
    db.commit()
    db.refresh(agente)
    return {"id": str(agente.id), "nome": agente.nome, "status": agente.status}


@router.post("/api/v1/dominio/hub/comandos")
async def criar_comando_agente(
    payload: ComandoCreateRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_gestor(current_user)
    agente = db.execute(
        select(DominioAgente).where(
            DominioAgente.id == payload.agente_id,
            DominioAgente.tenant_id == current_user.tenant_id,
        )
    ).scalars().first()
    if not agente:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agente não encontrado.")
    cmd = enfileirar_comando(
        db,
        tenant_id=current_user.tenant_id,
        agente_id=agente.id,
        comando=payload.comando,
        parametros=payload.parametros,
        solicitado_por=current_user.email,
    )
    return {"id": str(cmd.id), "comando": cmd.comando, "status": cmd.status}


@router.post("/api/v1/dominio/hub/vinculos")
async def salvar_vinculo_empresa(
    payload: VinculoCreateRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_gestor(current_user)
    try:
        v = vincular_empresa_manual(
            db,
            tenant_id=current_user.tenant_id,
            cliente_id=payload.cliente_id,
            codi_emp=payload.codi_emp,
            cnpj_dominio=payload.cnpj,
            razao_social_dominio=payload.razao_social_dominio,
            situacao_dominio=payload.situacao_dominio,
            regime_dominio=payload.regime_dominio,
            bloquear_sobrescrita_manual=payload.bloquear_sobrescrita_manual,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"id": str(v.id), "codi_emp": v.codi_emp, "cnpj": v.cnpj}


@router.delete("/api/v1/dominio/hub/vinculos/{vinculo_id}")
async def remover_vinculo_empresa(
    vinculo_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_gestor(current_user)
    v = db.execute(
        select(DominioEmpresaVinculo).where(
            DominioEmpresaVinculo.id == vinculo_id,
            DominioEmpresaVinculo.tenant_id == current_user.tenant_id,
        )
    ).scalars().first()
    if not v:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vínculo não encontrado.")
    db.delete(v)
    db.commit()
    return {"deleted": True}
