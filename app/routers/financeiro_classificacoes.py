"""Router de Classificação e Rateio (múltiplas contas) de Movimentações Financeiras."""
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.database import get_db
from app.services.financeiro.classificacao_rateio_service import (
    obter_detalhe_classificacao,
    salvar_classificacoes_movimentacao,
)

router = APIRouter(prefix="/api/financeiro/gerencial", tags=["Financeiro Classificações"])


class ClassificacaoRateioItem(BaseModel):
    plano_conta_id: UUID
    valor: Decimal
    descricao: Optional[str] = Field(default=None, max_length=255)


class ClassificacaoRateioPayload(BaseModel):
    itens: List[ClassificacaoRateioItem] = Field(default_factory=list)


@router.get("/movimentacoes/{mov_id}/classificacoes")
def get_classificacoes_movimentacao(
    mov_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Retorna os detalhes da movimentação e suas classificações atuais (única ou rateio)."""
    try:
        return obter_detalhe_classificacao(db=db, tenant_id=current_user.tenant_id, mov_id=mov_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.put("/movimentacoes/{mov_id}/classificacoes")
def put_classificacoes_movimentacao(
    mov_id: UUID,
    payload: ClassificacaoRateioPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Salva ou altera a classificação (única, rateio múltiplo ou parcial) de uma movimentação."""
    try:
        itens_dict = [
            {
                "plano_conta_id": item.plano_conta_id,
                "valor": item.valor,
                "descricao": item.descricao,
            }
            for item in payload.itens
        ]
        return salvar_classificacoes_movimentacao(
            db=db,
            tenant_id=current_user.tenant_id,
            mov_id=mov_id,
            itens=itens_dict,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
