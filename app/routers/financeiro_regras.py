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
    FinanceiroMovimentacao,
    FinanceiroPlanoConta,
    FinanceiroRegraClassificacao,
)
from app.routers.financeiro_depara import validar_conta_analitica
from app.services.financeiro.regras_classificacao_service import (
    aplicar_regras_em_pendentes,
    extrair_palavra_chave_regra,
    sugerir_classificacao_por_historico,
)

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


class RegraDeMovimentoCreate(BaseModel):
    movimentacao_id: UUID
    plano_conta_id: UUID
    texto_contem: Optional[str] = None
    aplicar_em_pendentes: bool = True


@router.post("")
def criar_regra(
    payload: RegraCreate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    texto = (payload.texto_contem or "").strip()
    if not texto:
        raise HTTPException(status_code=400, detail="Informe o texto a procurar na descrição.")
    validar_conta_analitica(db, current_user.tenant_id, payload.plano_conta_id)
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


@router.post("/criar-de-movimento")
def criar_regra_de_movimento(
    payload: RegraDeMovimentoCreate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Classifica o lançamento, cria regra automática ('Sempre classificar assim') e aplica nos pendentes."""
    mov = (
        db.query(FinanceiroMovimentacao)
        .filter(
            FinanceiroMovimentacao.id == payload.movimentacao_id,
            FinanceiroMovimentacao.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if not mov:
        raise HTTPException(status_code=404, detail="Movimentação não encontrada.")
    validar_conta_analitica(db, current_user.tenant_id, payload.plano_conta_id)

    texto_regra = (payload.texto_contem or "").strip() or extrair_palavra_chave_regra(mov.descricao)
    if not texto_regra:
        raise HTTPException(status_code=400, detail="Não foi possível extrair texto-chave para a regra.")

    mov.plano_conta_id = payload.plano_conta_id
    regra = FinanceiroRegraClassificacao(
        tenant_id=current_user.tenant_id,
        nome=texto_regra[:120],
        texto_contem=texto_regra[:180],
        tipo_movimento=mov.tipo if mov.tipo in ("entrada", "saida") else None,
        plano_conta_id=payload.plano_conta_id,
        prioridade=50,
        ativa=True,
        atualizado_em=agora_br(),
    )
    db.add(regra)
    db.commit()

    atualizadas = (
        aplicar_regras_em_pendentes(db=db, tenant_id=current_user.tenant_id)
        if payload.aplicar_em_pendentes
        else 0
    )
    return {
        "status": "ok",
        "texto_contem": regra.texto_contem,
        "pendentes_classificadas": atualizadas,
    }


@router.get("/sugestoes-pendentes")
def listar_sugestoes_pendentes(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Sugere plano de contas para movimentações pendentes usando histórico classificado."""
    mapa = sugerir_classificacao_por_historico(db=db, tenant_id=current_user.tenant_id)
    return {str(k): v for k, v in mapa.items()}
