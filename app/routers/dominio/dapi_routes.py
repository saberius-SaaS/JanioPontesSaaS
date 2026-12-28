"""
Rotas API da Prévia Validada da DAPI (ICMS-MG) — Fase C.
"""
from typing import Any, Dict, List
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import require_login
from app.database import get_db
from app.models.usuario import Usuario
from app.services.dominio.dapi_previa_service import (
    aprovar_lote_dapi,
    montar_previa_dapi,
)

router = APIRouter(prefix="/api/dominio/dapi", tags=["DAPI (ICMS-MG)"])


class DapiAprovacaoLoteRequest(BaseModel):
    competencia: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    cliente_ids: List[UUID] = Field(..., min_length=1, max_length=200)


@router.get("/previa/{cliente_id}")
async def obter_previa_dapi(
    cliente_id: UUID,
    competencia: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
) -> Dict[str, Any]:
    return montar_previa_dapi(
        db=db,
        tenant_id=current_user.tenant_id,
        cliente_id=cliente_id,
        competencia=competencia,
    )


@router.post("/aprovar-lote")
async def aprovar_dapi_em_lote(
    payload: DapiAprovacaoLoteRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
) -> Dict[str, Any]:
    return aprovar_lote_dapi(
        db=db,
        tenant_id=current_user.tenant_id,
        cliente_ids=payload.cliente_ids,
        competencia=payload.competencia,
        usuario_id=current_user.id,
    )
