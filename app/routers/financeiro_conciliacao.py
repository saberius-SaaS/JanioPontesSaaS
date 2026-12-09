"""Router do Motor de Conciliação Automática (Movimentação <-> Título em aberto)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.database import get_db
from app.services.financeiro.conciliacao_service import (
    executar_conciliacao_automatica,
    sugerir_conciliacoes_movimentos,
)

router = APIRouter(prefix="/api/financeiro/gerencial/conciliacao", tags=["Financeiro Conciliação"])


@router.get("/sugestoes")
def listar_sugestoes_conciliacao(
    tolerancia_dias: int = Query(default=15, ge=1, le=45),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista pares sugeridos entre movimentações bancárias e títulos em aberto."""
    return sugerir_conciliacoes_movimentos(
        db=db,
        tenant_id=current_user.tenant_id,
        tolerancia_dias=tolerancia_dias,
    )


@router.post("/auto")
def conciliar_automaticamente(
    score_minimo: int = Query(default=85, ge=70, le=100),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Efetua baixa e conciliação automática apenas de pares inequívocos (1-para-1)."""
    res = executar_conciliacao_automatica(
        db=db,
        tenant_id=current_user.tenant_id,
        score_minimo=score_minimo,
    )
    return {"status": "ok", **res}
