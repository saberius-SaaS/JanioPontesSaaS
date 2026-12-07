"""Router de Relatórios Gerenciais: Visão Consolidada, DRE Detalhada, Fluxo de Caixa e Aging."""
from __future__ import annotations

from datetime import date
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.database import get_db
from app.services.financeiro.relatorios_service import (
    exportar_dre_csv,
    gerar_aging_inadimplencia,
    gerar_dre_detalhada,
    gerar_fluxo_caixa,
    obter_visao_consolidada,
)

router = APIRouter(prefix="/api/financeiro/gerencial/relatorios", tags=["Financeiro Relatórios"])


@router.get("/visao-consolidada")
def visao_consolidada(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return obter_visao_consolidada(db=db, tenant_id=current_user.tenant_id)


@router.get("/dre-detalhada")
def dre_detalhada(
    data_inicio: date = Query(...),
    data_fim: date = Query(...),
    regime: str = Query("competencia", pattern="^(competencia|caixa)$"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return gerar_dre_detalhada(
        db=db,
        tenant_id=current_user.tenant_id,
        data_inicio=data_inicio,
        data_fim=data_fim,
        regime=regime,
    )


@router.get("/dre-csv")
def dre_csv(
    data_inicio: date = Query(...),
    data_fim: date = Query(...),
    regime: str = Query("competencia", pattern="^(competencia|caixa)$"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    dados = gerar_dre_detalhada(
        db=db,
        tenant_id=current_user.tenant_id,
        data_inicio=data_inicio,
        data_fim=data_fim,
        regime=regime,
    )
    conteudo = exportar_dre_csv(dados)
    return Response(
        content=conteudo.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="dre_{data_inicio}_{data_fim}.csv"'},
    )


@router.get("/fluxo-caixa")
def fluxo_caixa(
    data_inicio: date = Query(...),
    data_fim: date = Query(...),
    conta_bancaria_id: Optional[UUID] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return gerar_fluxo_caixa(
        db=db,
        tenant_id=current_user.tenant_id,
        data_inicio=data_inicio,
        data_fim=data_fim,
        conta_bancaria_id=conta_bancaria_id,
    )


@router.get("/aging")
def aging_inadimplencia(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return gerar_aging_inadimplencia(db=db, tenant_id=current_user.tenant_id)
