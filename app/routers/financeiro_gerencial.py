"""Router da camada gerencial financeira: Contas Bancárias, Plano de Contas e DRE (ADMIN)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.core.timezone import agora_br
from app.database import get_db
from app.models.financeiro_gerencial import (
    FinanceiroContaBancaria,
    FinanceiroMovimentacao,
    FinanceiroPlanoConta,
)

router = APIRouter(prefix="/api/financeiro/gerencial", tags=["Financeiro Gerencial"])


class ContaBancariaCreate(BaseModel):
    nome: str
    banco_codigo: Optional[str] = None
    agencia: Optional[str] = None
    conta: Optional[str] = None
    tipo: str = "corrente"
    saldo_inicial: Decimal = Decimal("0.00")


class PlanoContaCreate(BaseModel):
    codigo: str
    nome: str
    tipo: str  # receita, deducao, custo, despesa, imposto, resultado
    natureza: str = "devedora"
    conta_pai_id: Optional[UUID] = None
    aceita_lancamento: bool = True


@router.get("/contas-bancarias")
def listar_contas_bancarias(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    contas = (
        db.query(FinanceiroContaBancaria)
        .filter(FinanceiroContaBancaria.tenant_id == current_user.tenant_id)
        .order_by(FinanceiroContaBancaria.nome.asc())
        .all()
    )
    return [
        {
            "id": str(c.id),
            "nome": c.nome,
            "banco_codigo": c.banco_codigo,
            "agencia": c.agencia,
            "conta": c.conta,
            "tipo": c.tipo,
            "saldo_inicial": float(c.saldo_inicial or 0),
            "ativa": c.ativa,
        }
        for c in contas
    ]


@router.post("/contas-bancarias")
def criar_conta_bancaria(
    payload: ContaBancariaCreate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    conta = FinanceiroContaBancaria(
        tenant_id=current_user.tenant_id,
        nome=payload.nome.strip(),
        banco_codigo=payload.banco_codigo,
        agencia=payload.agencia,
        conta=payload.conta,
        tipo=payload.tipo,
        saldo_inicial=payload.saldo_inicial,
        ativa=True,
        atualizado_em=agora_br(),
    )
    db.add(conta)
    db.commit()
    db.refresh(conta)
    return {"id": str(conta.id), "nome": conta.nome}


@router.get("/plano-contas")
def listar_plano_contas(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    contas = (
        db.query(FinanceiroPlanoConta)
        .filter(FinanceiroPlanoConta.tenant_id == current_user.tenant_id)
        .order_by(FinanceiroPlanoConta.codigo.asc())
        .all()
    )
    return [
        {
            "id": str(c.id),
            "codigo": c.codigo,
            "nome": c.nome,
            "tipo": c.tipo,
            "natureza": c.natureza,
            "aceita_lancamento": c.aceita_lancamento,
            "ativa": c.ativa,
        }
        for c in contas
    ]


@router.post("/plano-contas")
def criar_plano_conta(
    payload: PlanoContaCreate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    if payload.tipo not in ("receita", "deducao", "custo", "despesa", "imposto", "resultado"):
        raise HTTPException(status_code=400, detail="Tipo de conta inválido.")
    conta = FinanceiroPlanoConta(
        tenant_id=current_user.tenant_id,
        codigo=payload.codigo.strip(),
        nome=payload.nome.strip(),
        tipo=payload.tipo,
        natureza=payload.natureza,
        conta_pai_id=payload.conta_pai_id,
        aceita_lancamento=payload.aceita_lancamento,
        ativa=True,
        atualizado_em=agora_br(),
    )
    db.add(conta)
    db.commit()
    db.refresh(conta)
    return {"id": str(conta.id), "codigo": conta.codigo, "nome": conta.nome}


@router.get("/dre")
def gerar_dre(
    data_inicio: date = Query(...),
    data_fim: date = Query(...),
    regime: str = Query("competencia", pattern="^(competencia|caixa)$"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Gera o Demonstrativo de Resultados (DRE) agrupado por tipo do Plano de Contas."""
    campo_data = (
        FinanceiroMovimentacao.data_competencia
        if regime == "competencia"
        else FinanceiroMovimentacao.data_caixa
    )
    rows = (
        db.query(
            FinanceiroPlanoConta.tipo,
            func.coalesce(func.sum(FinanceiroMovimentacao.valor), 0).label("total"),
        )
        .join(FinanceiroPlanoConta, FinanceiroMovimentacao.plano_conta_id == FinanceiroPlanoConta.id)
        .filter(
            FinanceiroMovimentacao.tenant_id == current_user.tenant_id,
            campo_data >= data_inicio,
            campo_data <= data_fim,
        )
        .group_by(FinanceiroPlanoConta.tipo)
        .all()
    )
    totais = {r.tipo: float(r.total or 0) for r in rows}
    receita = totais.get("receita", 0.0)
    deducao = totais.get("deducao", 0.0)
    custo = totais.get("custo", 0.0)
    despesa = totais.get("despesa", 0.0)
    imposto = totais.get("imposto", 0.0)
    resultado_liquido = receita - deducao - custo - despesa - imposto

    return {
        "regime": regime,
        "periodo": {"inicio": data_inicio.isoformat(), "fim": data_fim.isoformat()},
        "grupos": totais,
        "resultado_liquido": round(resultado_liquido, 2),
    }
