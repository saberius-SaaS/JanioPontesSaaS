"""Router de Regras de Classificação Automática para extratos bancários."""
from __future__ import annotations

from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.core.timezone import agora_br
from app.database import get_db
from app.models.financeiro_gerencial import (
    FinanceiroPlanoConta,
    FinanceiroRegraClassificacao,
)
from app.services.financeiro.regras_classificacao_service import aplicar_regras_em_pendentes

router = APIRouter(
    prefix="/api/financeiro/gerencial/regras-classificacao",
    tags=["Financeiro Regras"],
)


class RegraCreate(BaseModel):
    nome: Optional[str] = None
    texto_contem: str
    tipo_movimento: Optional[str] = None  # entrada | saida | None
    plano_conta_id: UUID
    prioridade: int = 100


@router.get("")
def listar_regras(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    rows = (
        db.query(
            FinanceiroRegraClassificacao,
            FinanceiroPlanoConta.codigo,
            FinanceiroPlanoConta.nome,
        )
        .join(
            FinanceiroPlanoConta,
            FinanceiroRegraClassificacao.plano_conta_id == FinanceiroPlanoConta.id,
        )
        .filter(FinanceiroRegraClassificacao.tenant_id == current_user.tenant_id)
        .order_by(FinanceiroRegraClassificacao.prioridade.asc())
        .all()
    )
    return [
        {
            "id": str(r.id),
            "nome": r.nome,
            "texto_contem": r.texto_contem,
            "tipo_movimento": r.tipo_movimento,
            "plano_conta_id": str(r.plano_conta_id),
            "plano_label": f"{cod} · {pnome}",
            "prioridade": r.prioridade,
            "ativa": r.ativa,
        }
        for r, cod, pnome in rows
    ]


@router.post("")
def criar_regra(
    payload: RegraCreate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    texto = (payload.texto_contem or "").strip()
    if not texto:
        raise HTTPException(status_code=400, detail="Informe o texto a procurar na descrição.")
    tipo_mov = payload.tipo_movimento if payload.tipo_movimento in ("entrada", "saida") else None
    regra = FinanceiroRegraClassificacao(
        tenant_id=current_user.tenant_id,
        nome=(payload.nome or texto)[:120],
        texto_contem=texto[:180],
        tipo_movimento=tipo_mov,
        plano_conta_id=payload.plano_conta_id,
        prioridade=payload.prioridade,
        ativa=True,
        atualizado_em=agora_br(),
    )
    db.add(regra)
    db.commit()
    db.refresh(regra)
    return {"id": str(regra.id), "texto_contem": regra.texto_contem}


@router.delete("/{regra_id}")
def excluir_regra(
    regra_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    regra = (
        db.query(FinanceiroRegraClassificacao)
        .filter(
            FinanceiroRegraClassificacao.id == regra_id,
            FinanceiroRegraClassificacao.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if not regra:
        raise HTTPException(status_code=404, detail="Regra não encontrada.")
    db.delete(regra)
    db.commit()
    return {"status": "ok"}


@router.post("/aplicar-pendentes")
def aplicar_regras_pendentes(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    atualizadas = aplicar_regras_em_pendentes(db=db, tenant_id=current_user.tenant_id)
    return {"status": "ok", "atualizadas": atualizadas}
