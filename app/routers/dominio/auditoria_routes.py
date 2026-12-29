"""
Rotas ADMIN do Motor de Auditoria Preventiva, Integração CFO/Reforma e Relatório PDF (Marco 3).
"""
from datetime import date
import re
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_login
from app.database import get_db
from app.models.dominio import DominioEmpresaVinculo
from app.models.usuario import Usuario
from app.services.dominio import (
    alimentar_cfo_e_reforma_por_dominio,
    executar_auditoria_preventiva,
    executar_inteligencia_continua_lote,
    gerar_relatorio_auditoria_pdf,
    silenciar_achado,
)

router = APIRouter(prefix="/api/v1/dominio/hub", tags=["Dominio Auditoria"])


def _require_admin(user: Usuario) -> None:
    if (user.nivel or "").upper() != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso exclusivo de administradores (ADMIN).",
        )


class ExecutarAuditoriaRequest(BaseModel):
    cliente_id: uuid.UUID
    competencia: str = Field(..., max_length=10)


class ExecutarAuditoriaLoteRequest(BaseModel):
    competencia: str = Field(..., pattern=r"^\d{2}/\d{4}$")


class SilenciarAchadoRequest(BaseModel):
    cliente_id: uuid.UUID
    regra_codigo: str = Field(..., max_length=60)
    motivo: str = Field(..., min_length=3, max_length=1000)
    valido_ate: Optional[date] = None


@router.post("/auditoria/executar")
async def executar_auditoria_cliente(
    payload: ExecutarAuditoriaRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    try:
        return executar_auditoria_preventiva(
            db,
            tenant_id=current_user.tenant_id,
            cliente_id=payload.cliente_id,
            competencia=payload.competencia,
            criar_tarefas_auditar=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/inteligencia/executar-lote")
async def executar_inteligencia_lote(
    payload: ExecutarAuditoriaLoteRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    """Alimenta CFO Virtual, Reforma Tributária e Planejamento Tributário em lote para competências validadas."""
    _require_admin(current_user)
    return executar_inteligencia_continua_lote(
        db,
        tenant_id=current_user.tenant_id,
        competencia=payload.competencia,
        usuario_email=current_user.email,
    )


@router.post("/auditoria/executar-lote")
async def executar_auditoria_lote(
    payload: ExecutarAuditoriaLoteRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    """Executa auditoria preventiva (Shadow Mode) para todas as empresas vinculadas do tenant na competência."""
    _require_admin(current_user)
    vinculos = db.execute(
        select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == current_user.tenant_id)
    ).scalars().all()
    avaliadas = 0
    total_achados = 0
    for v in vinculos:
        res = executar_auditoria_preventiva(
            db,
            tenant_id=current_user.tenant_id,
            cliente_id=v.cliente_id,
            competencia=payload.competencia,
            criar_tarefas_auditar=False,
        )
        avaliadas += 1
        total_achados += int(res.get("achados_abertos", 0) or 0)
    return {
        "competencia": payload.competencia,
        "empresas_avaliadas": avaliadas,
        "achados_abertos": total_achados,
    }


@router.post("/auditoria/silenciar")
async def silenciar_achado_cliente(
    payload: SilenciarAchadoRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    sil = silenciar_achado(
        db,
        tenant_id=current_user.tenant_id,
        cliente_id=payload.cliente_id,
        regra_codigo=payload.regra_codigo,
        motivo=payload.motivo,
        aprovado_por=current_user.email,
        valido_ate=payload.valido_ate,
    )
    return {"id": str(sil.id), "regra_codigo": sil.regra_codigo}


@router.post("/integrar-modulos")
async def integrar_cfo_reforma_cliente(
    payload: ExecutarAuditoriaRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    try:
        return alimentar_cfo_e_reforma_por_dominio(
            db,
            tenant_id=current_user.tenant_id,
            cliente_id=payload.cliente_id,
            competencia=payload.competencia,
            usuario_email=current_user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/inteligencia/executar-lote")
async def executar_inteligencia_lote(
    payload: ExecutarAuditoriaLoteRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    """Alimenta CFO Virtual, Reforma Tributária e Planejamento Tributário em lote para competências validadas."""
    _require_admin(current_user)
    return executar_inteligencia_continua_lote(
        db,
        tenant_id=current_user.tenant_id,
        competencia=payload.competencia,
        usuario_email=current_user.email,
    )


@router.get("/auditoria/pdf")
async def baixar_pdf_auditoria(
    competencia: str,
    departamento: Optional[str] = None,
    cliente_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    if cliente_id is None:
        _require_admin(current_user)
    comp_clean = competencia.strip()
    if not re.fullmatch(r"\d{2}/\d{4}", comp_clean):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Competência inválida. Use o formato MM/AAAA.",
        )
    dep_clean = (departamento or "").strip().upper()
    if dep_clean and dep_clean not in {"FISCAL", "CONTABIL", "PESSOAL", "SOCIETARIO", "TODOS", "ALL"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Departamento inválido.",
        )
    try:
        pdf_bytes = gerar_relatorio_auditoria_pdf(
            db,
            tenant_id=current_user.tenant_id,
            competencia=comp_clean,
            departamento=dep_clean or None,
            cliente_id=cliente_id,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    dep_suf = f"_{dep_clean}" if dep_clean and dep_clean not in ("TODOS", "ALL") else ""
    cli_suf = f"_cli_{str(cliente_id)[:8]}" if cliente_id else ""
    safe_comp = comp_clean.replace("/", "-")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="auditoria_dominio{dep_suf}{cli_suf}_{safe_comp}.pdf"'
        },
    )
