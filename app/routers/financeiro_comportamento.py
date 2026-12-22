"""Router da Análise de Comportamento do Negócio no Painel Financeiro."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.database import get_db
from app.services.financeiro.comportamento_service import gerar_analise_comportamento

router = APIRouter(prefix="/api/financeiro/gerencial/comportamento", tags=["Financeiro Comportamento"])


def _parse_sm_por_ano(raw: str | None) -> dict[int, float] | None:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            return None
        resultado: dict[int, float] = {}
        for k, v in parsed.items():
            ano = int(k)
            val = float(v)
            if 2000 <= ano <= 2100 and val > 0:
                resultado[ano] = val
        return resultado or None
    except (ValueError, TypeError):
        return None


@router.get("")
def obter_comportamento_negocio(
    meses: int = Query(default=24, ge=6, le=60),
    anos_mapa: int = Query(default=3, ge=3, le=5),
    salario_minimo: float | None = Query(default=None, gt=0),
    sm_por_ano: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return gerar_analise_comportamento(
        db=db,
        tenant_id=current_user.tenant_id,
        meses_evolucao=meses,
        anos_mapa=anos_mapa,
        salario_minimo=salario_minimo,
        salarios_minimos_por_ano=_parse_sm_por_ano(sm_por_ano),
    )
