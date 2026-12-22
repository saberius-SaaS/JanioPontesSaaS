"""Router da Análise de Comportamento do Negócio no Painel Financeiro."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.database import get_db
from app.services.financeiro.comportamento_service import gerar_analise_comportamento

router = APIRouter(prefix="/api/financeiro/gerencial/comportamento", tags=["Financeiro Comportamento"])


@router.get("")
def obter_comportamento_negocio(
    meses: int = Query(default=24, ge=6, le=60),
    anos_mapa: int = Query(default=3, ge=3, le=5),
    salario_minimo: float | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return gerar_analise_comportamento(
        db=db,
        tenant_id=current_user.tenant_id,
        meses_evolucao=meses,
        anos_mapa=anos_mapa,
        salario_minimo=salario_minimo,
    )
