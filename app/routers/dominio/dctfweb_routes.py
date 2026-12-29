"""
Rotas API da Prévia Validada — DCTFWeb / EFD-Reinf / Folha (Fase D).
"""
from typing import Any, Dict
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_login
from app.database import get_db
from app.models.usuario import Usuario
from app.services.dominio.dctfweb_previa_service import montar_previa_dctfweb

router = APIRouter(prefix="/api/dominio/dctfweb", tags=["DCTFWeb / EFD-Reinf / Folha"])


@router.get("/previa/{cliente_id}")
async def obter_previa_dctfweb(
    cliente_id: UUID,
    competencia: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
) -> Dict[str, Any]:
    return montar_previa_dctfweb(
        db=db,
        tenant_id=current_user.tenant_id,
        cliente_id=cliente_id,
        competencia=competencia,
    )
