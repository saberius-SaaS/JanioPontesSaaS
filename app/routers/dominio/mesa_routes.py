"""
Rotas da Mesa de Fechamento por Regime e Cockpit do Cliente (Fase A).
"""
import re
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_login
from app.core.timezone import formatar_brasilia, hoje_br
from app.database import get_db
from app.models.cliente import Cliente
from app.models.usuario import Usuario
from app.services.dominio.mesa_fechamento_service import (
    carregar_aba_cockpit,
    montar_mesa_fechamento,
)

templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia

router = APIRouter(tags=["Mesa de Fechamento"])


def _competencia_valida(competencia: Optional[str]) -> str:
    mes_atual = hoje_br().strftime("%m/%Y")
    if competencia and re.fullmatch(r"\d{2}/\d{4}", competencia.strip()):
        return competencia.strip()
    return mes_atual


class AprovarLoteMesaRequest(BaseModel):
    competencia: str = Field(..., pattern=r"^\d{2}/\d{4}$")
    cliente_ids: List[uuid.UUID] = Field(..., min_length=1)


@router.get("/fechamento", response_class=HTMLResponse)
async def pagina_mesa_fechamento(
    request: Request,
    competencia: Optional[str] = None,
    regime: Optional[str] = None,
    status_filtro: Optional[str] = None,
    busca: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    comp_ativa = _competencia_valida(competencia)
    dados = montar_mesa_fechamento(
        db,
        tenant_id=current_user.tenant_id,
        competencia=comp_ativa,
        regime=regime,
        status_filtro=status_filtro,
        busca=busca,
    )
    return templates.TemplateResponse(
        request,
        "mesa_fechamento.html",
        {
            "user": current_user,
            "competencia_ativa": comp_ativa,
            "regime_filtro": (regime or "TODOS").upper(),
            "status_filtro": (status_filtro or "TODOS").upper(),
            "busca": busca or "",
            "mesa": dados,
        },
    )


@router.get("/clientes/{cliente_id}/cockpit", response_class=HTMLResponse)
async def pagina_cliente_cockpit(
    request: Request,
    cliente_id: uuid.UUID,
    competencia: Optional[str] = None,
    aba: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    comp_ativa = _competencia_valida(competencia)
    cliente = db.execute(
        select(Cliente).where(
            Cliente.id == cliente_id,
            Cliente.tenant_id == current_user.tenant_id,
        )
    ).scalars().first()
    if not cliente:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cliente não encontrado.")
    aba_ativa = (aba or "visao_geral").strip().lower()
    if aba_ativa not in ("visao_geral", "declaracoes", "auditoria", "inteligencia"):
        aba_ativa = "visao_geral"
    return templates.TemplateResponse(
        request,
        "cliente_cockpit.html",
        {
            "user": current_user,
            "cliente": cliente,
            "competencia_ativa": comp_ativa,
            "aba_ativa": aba_ativa,
        },
    )


@router.get("/api/v1/dominio/mesa/cliente/{cliente_id}/aba/{aba}")
async def api_cockpit_aba(
    cliente_id: uuid.UUID,
    aba: str,
    competencia: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    comp_ativa = _competencia_valida(competencia)
    try:
        return carregar_aba_cockpit(
            db,
            tenant_id=current_user.tenant_id,
            cliente_id=cliente_id,
            competencia=comp_ativa,
            aba=aba,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/api/v1/dominio/mesa/aprovar-lote")
async def api_mesa_aprovar_lote(
    payload: AprovarLoteMesaRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    """Registra liberação em lote dos clientes Prontos para entrega no Domínio (Fase A)."""
    mesa = montar_mesa_fechamento(
        db,
        tenant_id=current_user.tenant_id,
        competencia=payload.competencia,
    )
    prontos_ids = {
        item["cliente_id"] for item in mesa["linhas"] if item["semaforo"] == "PRONTO"
    }
    selecionados = [str(cid) for cid in payload.cliente_ids]
    aprovados = [cid for cid in selecionados if cid in prontos_ids]
    ignorados = [cid for cid in selecionados if cid not in prontos_ids]
    return {
        "competencia": payload.competencia,
        "aprovados_count": len(aprovados),
        "ignorados_count": len(ignorados),
        "aprovados": aprovados,
        "ignorados": ignorados,
        "modo": "PRONTO_PARA_DOMINIO",
    }
