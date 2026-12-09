"""Router de Fornecedores (Contas a Pagar) e seleção completa de Clientes do SaaS."""
from __future__ import annotations

from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.core.timezone import agora_br
from app.database import get_db
from app.models.cliente import Cliente
from app.models.financeiro import OmieClienteVinculo
from app.models.financeiro_gerencial import FinanceiroFornecedor, FinanceiroPlanoConta
from app.routers.financeiro_depara import validar_conta_analitica

router = APIRouter(prefix="/api/financeiro/gerencial", tags=["Financeiro Fornecedores"])


class FornecedorPayload(BaseModel):
    nome: str
    cnpj_cpf: Optional[str] = None
    plano_conta_id: Optional[UUID] = None
    telefone: Optional[str] = None
    email: Optional[str] = None
    observacoes: Optional[str] = None
    ativo: bool = True


@router.get("/clientes-opcoes")
def listar_clientes_opcoes_financeiro(
    apenas_ativos: bool = Query(default=True),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Retorna todos os clientes do SaaS (com ou sem vínculo Omie) para Títulos e Contratos."""
    q = (
        db.query(Cliente, OmieClienteVinculo.codigo_cliente_omie)
        .outerjoin(OmieClienteVinculo, OmieClienteVinculo.cliente_id == Cliente.id)
        .filter(Cliente.tenant_id == current_user.tenant_id)
    )
    if apenas_ativos:
        q = q.filter(Cliente.status == "ATIVO")
    rows = q.order_by(Cliente.cliente.asc()).limit(1000).all()
    return [
        {
            "cliente_id": str(cli.id),
            "cliente_nome": cli.cliente,
            "cnpj": cli.cnpj or "",
            "codigo_cliente_omie": cod_omie,
            "vinculado_omie": bool(cod_omie),
        }
        for cli, cod_omie in rows
    ]


@router.get("/fornecedores")
def listar_fornecedores(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    rows = (
        db.query(FinanceiroFornecedor, FinanceiroPlanoConta.codigo, FinanceiroPlanoConta.nome)
        .outerjoin(FinanceiroPlanoConta, FinanceiroFornecedor.plano_conta_id == FinanceiroPlanoConta.id)
        .filter(FinanceiroFornecedor.tenant_id == current_user.tenant_id)
        .order_by(FinanceiroFornecedor.nome.asc())
        .all()
    )
    return [
        {
            "id": str(f.id),
            "nome": f.nome,
            "cnpj_cpf": f.cnpj_cpf or "",
            "plano_conta_id": str(f.plano_conta_id) if f.plano_conta_id else None,
            "plano_label": f"{cod} · {pnome}" if cod else None,
            "telefone": f.telefone or "",
            "email": f.email or "",
            "observacoes": f.observacoes or "",
            "ativo": f.ativo,
        }
        for f, cod, pnome in rows
    ]


@router.post("/fornecedores")
def criar_fornecedor(
    payload: FornecedorPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    nome = (payload.nome or "").strip()
    if not nome:
        raise HTTPException(status_code=400, detail="Informe o nome do fornecedor.")
    if payload.plano_conta_id:
        validar_conta_analitica(db, current_user.tenant_id, payload.plano_conta_id)

    forn = FinanceiroFornecedor(
        tenant_id=current_user.tenant_id,
        nome=nome[:180],
        cnpj_cpf=payload.cnpj_cpf.strip()[:20] if payload.cnpj_cpf else None,
        plano_conta_id=payload.plano_conta_id,
        telefone=payload.telefone.strip()[:40] if payload.telefone else None,
        email=payload.email.strip()[:180] if payload.email else None,
        observacoes=payload.observacoes,
        ativo=payload.ativo,
        atualizado_em=agora_br(),
    )
    db.add(forn)
    db.commit()
    db.refresh(forn)
    return {"id": str(forn.id), "nome": forn.nome}


@router.put("/fornecedores/{fornecedor_id}")
def atualizar_fornecedor(
    fornecedor_id: UUID,
    payload: FornecedorPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    forn = (
        db.query(FinanceiroFornecedor)
        .filter(
            FinanceiroFornecedor.id == fornecedor_id,
            FinanceiroFornecedor.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if not forn:
        raise HTTPException(status_code=404, detail="Fornecedor não encontrado.")
    if payload.plano_conta_id:
        validar_conta_analitica(db, current_user.tenant_id, payload.plano_conta_id)

    forn.nome = (payload.nome or forn.nome).strip()[:180]
    forn.cnpj_cpf = payload.cnpj_cpf.strip()[:20] if payload.cnpj_cpf else None
    forn.plano_conta_id = payload.plano_conta_id
    forn.telefone = payload.telefone.strip()[:40] if payload.telefone else None
    forn.email = payload.email.strip()[:180] if payload.email else None
    forn.observacoes = payload.observacoes
    forn.ativo = payload.ativo
    forn.atualizado_em = agora_br()
    db.commit()
    return {"id": str(forn.id), "nome": forn.nome}
