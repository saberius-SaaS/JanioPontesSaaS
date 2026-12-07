"""Serviço de Regras de Classificação Automática para movimentações de extrato bancário."""
from __future__ import annotations

from typing import List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.models.financeiro_gerencial import (
    FinanceiroMovimentacao,
    FinanceiroRegraClassificacao,
)


def carregar_regras_ativas(db: Session, tenant_id: UUID) -> List[FinanceiroRegraClassificacao]:
    """Carrega regras ativas ordenadas por prioridade (menor número = maior prioridade)."""
    regras = (
        db.query(FinanceiroRegraClassificacao)
        .filter(
            FinanceiroRegraClassificacao.tenant_id == tenant_id,
            FinanceiroRegraClassificacao.ativa.is_(True),
        )
        .order_by(
            FinanceiroRegraClassificacao.prioridade.asc(),
            FinanceiroRegraClassificacao.atualizado_em.desc(),
        )
        .all()
    )
    return [r for r in regras if hasattr(r, "texto_contem")]


def encontrar_plano_por_regra(
    regras: List[FinanceiroRegraClassificacao],
    descricao: str,
    tipo_mov: str,
) -> Optional[UUID]:
    """Retorna o plano_conta_id da primeira regra compatível com descrição e tipo."""
    desc_lower = (descricao or "").lower()
    if not desc_lower or not regras:
        return None
    for regra in regras:
        alvo = (regra.texto_contem or "").strip().lower()
        if not alvo:
            continue
        if regra.tipo_movimento and regra.tipo_movimento != tipo_mov:
            continue
        if alvo in desc_lower:
            return regra.plano_conta_id
    return None


def aplicar_regras_em_pendentes(db: Session, tenant_id: UUID) -> int:
    """Aplica regras ativas em todas as movimentações ainda sem classificação."""
    regras = carregar_regras_ativas(db=db, tenant_id=tenant_id)
    if not regras:
        return 0

    pendentes = (
        db.query(FinanceiroMovimentacao)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            FinanceiroMovimentacao.plano_conta_id.is_(None),
        )
        .all()
    )
    atualizadas = 0
    for mov in pendentes:
        plano_id = encontrar_plano_por_regra(regras, mov.descricao, mov.tipo)
        if plano_id:
            mov.plano_conta_id = plano_id
            mov.conciliado = True
            atualizadas += 1

    if atualizadas > 0:
        db.commit()
    return atualizadas
