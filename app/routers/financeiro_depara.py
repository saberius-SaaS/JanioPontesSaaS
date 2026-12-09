"""Router de De-Para entre Categorias da Omie e Plano de Contas Gerencial do SaaS."""
from __future__ import annotations

from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.core.timezone import agora_br
from app.database import get_db
from app.models.financeiro_gerencial import FinanceiroDeParaOmie, FinanceiroPlanoConta
from app.services.omie.client import OmieAPIError, OmieClient

router = APIRouter(prefix="/api/financeiro/gerencial", tags=["Financeiro De-Para Omie"])


class DeParaOmieCreate(BaseModel):
    codigo_categoria_omie: str
    nome_categoria_omie: str = ""
    plano_conta_id: UUID


def validar_conta_analitica(db: Session, tenant_id: UUID, plano_conta_id: UUID) -> FinanceiroPlanoConta:
    """Garante que a conta do Plano de Contas existe, pertence ao tenant e aceita lançamento."""
    conta = (
        db.query(FinanceiroPlanoConta)
        .filter(
            FinanceiroPlanoConta.id == plano_conta_id,
            FinanceiroPlanoConta.tenant_id == tenant_id,
        )
        .first()
    )
    if not conta:
        raise HTTPException(status_code=404, detail="Conta do Plano de Contas não encontrada.")
    if not conta.aceita_lancamento:
        raise HTTPException(
            status_code=400,
            detail=f"A conta '{conta.codigo} - {conta.nome}' é sintética e não aceita lançamentos diretos.",
        )
    return conta


@router.get("/omie/categorias")
async def listar_categorias_omie(
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista categorias financeiras da Omie para mapeamento De-Para."""
    try:
        resp = await OmieClient().listar_categorias(pagina=1, registros_por_pagina=200)
        itens = resp.get("categoria_cadastro") or []
        return [
            {
                "codigo": str(c.get("codigo") or "").strip(),
                "descricao": c.get("descricao") or "",
                "conta_receita": str(c.get("conta_receita") or "N") == "S",
                "conta_despesa": str(c.get("conta_despesa") or "N") == "S",
                "inativa": str(c.get("conta_inativa") or "N") == "S",
            }
            for c in itens
            if c.get("codigo")
        ]
    except OmieAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/depara-omie")
def listar_depara_omie(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista todos os mapeamentos De-Para (Categoria Omie -> Plano de Contas SaaS)."""
    rows = (
        db.query(FinanceiroDeParaOmie, FinanceiroPlanoConta.codigo, FinanceiroPlanoConta.nome)
        .join(FinanceiroPlanoConta, FinanceiroDeParaOmie.plano_conta_id == FinanceiroPlanoConta.id)
        .filter(FinanceiroDeParaOmie.tenant_id == current_user.tenant_id)
        .order_by(FinanceiroDeParaOmie.codigo_categoria_omie.asc())
        .all()
    )
    return [
        {
            "id": str(dp.id),
            "codigo_categoria_omie": dp.codigo_categoria_omie,
            "nome_categoria_omie": dp.nome_categoria_omie or "",
            "plano_conta_id": str(dp.plano_conta_id),
            "plano_label": f"{cod} · {nome}",
        }
        for dp, cod, nome in rows
    ]


@router.post("/depara-omie")
def salvar_depara_omie(
    payload: DeParaOmieCreate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Cria ou atualiza um mapeamento De-Para entre categoria Omie e conta analítica."""
    codigo = (payload.codigo_categoria_omie or "").strip()
    if not codigo:
        raise HTTPException(status_code=400, detail="Informe o código da categoria Omie.")

    validar_conta_analitica(db, current_user.tenant_id, payload.plano_conta_id)

    existente = (
        db.query(FinanceiroDeParaOmie)
        .filter(
            FinanceiroDeParaOmie.tenant_id == current_user.tenant_id,
            FinanceiroDeParaOmie.codigo_categoria_omie == codigo,
        )
        .first()
    )
    if existente:
        existente.nome_categoria_omie = (payload.nome_categoria_omie or "").strip()[:150] or None
        existente.plano_conta_id = payload.plano_conta_id
        existente.atualizado_em = agora_br()
        obj = existente
    else:
        obj = FinanceiroDeParaOmie(
            tenant_id=current_user.tenant_id,
            codigo_categoria_omie=codigo[:64],
            nome_categoria_omie=(payload.nome_categoria_omie or "").strip()[:150] or None,
            plano_conta_id=payload.plano_conta_id,
            atualizado_em=agora_br(),
        )
        db.add(obj)

    db.commit()
    db.refresh(obj)
    return {"id": str(obj.id), "codigo_categoria_omie": obj.codigo_categoria_omie}


@router.delete("/depara-omie/{depara_id}")
def excluir_depara_omie(
    depara_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Remove um mapeamento De-Para Omie."""
    obj = (
        db.query(FinanceiroDeParaOmie)
        .filter(
            FinanceiroDeParaOmie.id == depara_id,
            FinanceiroDeParaOmie.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if not obj:
        raise HTTPException(status_code=404, detail="Mapeamento não encontrado.")
    db.delete(obj)
    db.commit()
    return {"status": "ok"}
