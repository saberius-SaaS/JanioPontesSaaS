"""Router de Contas a Receber/Pagar, Contratos Próprios e Conciliação Bancária."""
from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal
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
from app.models.financeiro import FinanceiroContrato, FinanceiroTitulo
from app.models.financeiro_gerencial import FinanceiroFornecedor
from app.routers.financeiro_depara import validar_conta_analitica
from app.services.financeiro.titulos_contratos_service import (
    atualizar_titulo_gerencial,
    atualizar_titulos_vencidos,
    baixar_titulo_gerencial,
    cancelar_titulo_gerencial,
    conciliar_movimento_com_titulo,
    estornar_baixa_titulo,
    gerar_titulo_de_contrato,
    listar_titulos_gerenciais,
)

router = APIRouter(prefix="/api/financeiro/gerencial", tags=["Financeiro Títulos e Contratos"])


class TituloCreate(BaseModel):
    natureza: str = "pagar"  # receber | pagar
    origem: str = "manual"
    cliente_id: Optional[UUID] = None
    fornecedor_id: Optional[UUID] = None
    fornecedor_nome: Optional[str] = None
    plano_conta_id: Optional[UUID] = None
    conta_bancaria_id: Optional[UUID] = None
    numero_documento: Optional[str] = None
    descricao: str
    parcela: Optional[str] = None
    quantidade_parcelas: int = 1
    valor: Decimal
    data_vencimento: date


class TituloUpdate(BaseModel):
    cliente_id: Optional[UUID] = None
    fornecedor_id: Optional[UUID] = None
    fornecedor_nome: Optional[str] = None
    plano_conta_id: Optional[UUID] = None
    conta_bancaria_id: Optional[UUID] = None
    numero_documento: Optional[str] = None
    descricao: Optional[str] = None
    valor: Optional[Decimal] = None
    data_vencimento: Optional[date] = None


class BaixaTituloPayload(BaseModel):
    data_pagamento: date
    valor_pago: Optional[Decimal] = None
    juros: Decimal = Decimal("0")
    desconto: Decimal = Decimal("0")
    conta_bancaria_id: Optional[UUID] = None
    gerar_movimentacao: bool = True


class ContratoCreate(BaseModel):
    cliente_id: UUID
    origem: str = "saas"
    numero_contrato: Optional[str] = None
    descricao: Optional[str] = None
    plano_conta_id: Optional[UUID] = None
    valor_mensal: Decimal
    dia_vencimento: Optional[int] = 10
    vigencia_inicio: Optional[date] = None
    vigencia_fim: Optional[date] = None


class GerarTituloContratoPayload(BaseModel):
    data_vencimento: date
    numero_documento: Optional[str] = None


class ConciliarPayload(BaseModel):
    titulo_id: UUID


@router.get("/titulos")
def listar_titulos(
    natureza: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    origem: Optional[str] = Query(default=None),
    busca: Optional[str] = Query(default=None),
    data_inicio: Optional[date] = Query(default=None),
    data_fim: Optional[date] = Query(default=None),
    plano_conta_id: Optional[UUID] = Query(default=None),
    limit: int = Query(default=150, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return listar_titulos_gerenciais(
        db=db,
        tenant_id=current_user.tenant_id,
        natureza=natureza,
        status=status,
        origem=origem,
        busca=busca,
        data_inicio=data_inicio,
        data_fim=data_fim,
        plano_conta_id=plano_conta_id,
        limit=limit,
    )


@router.post("/titulos")
def criar_titulo(
    payload: TituloCreate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    if payload.natureza not in ("receber", "pagar"):
        raise HTTPException(status_code=400, detail="Natureza deve ser 'receber' ou 'pagar'.")
    if payload.natureza == "receber" and not payload.cliente_id and not payload.fornecedor_nome:
        raise HTTPException(status_code=400, detail="Informe o cliente ou sacado para Contas a Receber.")
    if payload.natureza == "pagar" and not payload.fornecedor_id and not payload.fornecedor_nome and not payload.cliente_id:
        raise HTTPException(status_code=400, detail="Informe o fornecedor/beneficiário para Contas a Pagar.")
    if payload.plano_conta_id:
        validar_conta_analitica(db, current_user.tenant_id, payload.plano_conta_id)

    fornecedor_nome = payload.fornecedor_nome.strip() if payload.fornecedor_nome else None
    plano_id = payload.plano_conta_id
    if payload.fornecedor_id:
        forn = (
            db.query(FinanceiroFornecedor)
            .filter(
                FinanceiroFornecedor.id == payload.fornecedor_id,
                FinanceiroFornecedor.tenant_id == current_user.tenant_id,
            )
            .first()
        )
        if forn:
            fornecedor_nome = fornecedor_nome or forn.nome
            plano_id = plano_id or forn.plano_conta_id

    qtd = max(1, min(60, int(payload.quantidade_parcelas or 1)))
    primeiro_id = None
    status_inicial = "aberto"
    for i in range(qtd):
        mes_total = (payload.data_vencimento.month - 1) + i
        ano = payload.data_vencimento.year + (mes_total // 12)
        mes = (mes_total % 12) + 1
        ultimo_dia = calendar.monthrange(ano, mes)[1]
        venc_i = date(ano, mes, min(payload.data_vencimento.day, ultimo_dia))
        parcela_str = f"{i + 1}/{qtd}" if qtd > 1 else payload.parcela
        desc_i = f"{payload.descricao.strip()} ({i + 1}/{qtd})" if qtd > 1 else payload.descricao.strip()

        titulo = FinanceiroTitulo(
            tenant_id=current_user.tenant_id,
            natureza=payload.natureza,
            origem=payload.origem,
            cliente_id=payload.cliente_id,
            fornecedor_id=payload.fornecedor_id,
            fornecedor_nome=fornecedor_nome,
            plano_conta_id=plano_id,
            conta_bancaria_id=payload.conta_bancaria_id,
            numero_documento=payload.numero_documento,
            descricao=desc_i,
            parcela=parcela_str,
            valor=abs(payload.valor),
            data_vencimento=venc_i,
            status=status_inicial,
            atualizado_em=agora_br(),
        )
        db.add(titulo)
        if i == 0:
            db.flush()
            primeiro_id = titulo.id

    db.commit()
    return {"id": str(primeiro_id), "status": status_inicial, "parcelas_criadas": qtd}


@router.post("/titulos/{titulo_id}/baixar")
def baixar_titulo(
    titulo_id: UUID,
    payload: BaixaTituloPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    try:
        titulo = baixar_titulo_gerencial(
            db=db,
            tenant_id=current_user.tenant_id,
            titulo_id=titulo_id,
            data_pagamento=payload.data_pagamento,
            valor_pago=payload.valor_pago,
            conta_bancaria_id=payload.conta_bancaria_id,
            criado_por=current_user.email,
            gerar_movimentacao=payload.gerar_movimentacao,
            juros=payload.juros,
            desconto=payload.desconto,
        )
        return {"status": "ok", "titulo_id": str(titulo.id), "titulo_status": titulo.status}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/titulos/{titulo_id}")
def editar_titulo(
    titulo_id: UUID,
    payload: TituloUpdate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    if payload.plano_conta_id:
        validar_conta_analitica(db, current_user.tenant_id, payload.plano_conta_id)
    try:
        titulo = atualizar_titulo_gerencial(
            db=db,
            tenant_id=current_user.tenant_id,
            titulo_id=titulo_id,
            dados=payload.model_dump(exclude_unset=True),
        )
        return {"status": "ok", "id": str(titulo.id), "titulo_status": titulo.status}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/titulos/{titulo_id}/cancelar")
def cancelar_titulo(
    titulo_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    try:
        titulo = cancelar_titulo_gerencial(db=db, tenant_id=current_user.tenant_id, titulo_id=titulo_id)
        return {"status": "ok", "id": str(titulo.id), "titulo_status": titulo.status}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/titulos/{titulo_id}/estornar")
def estornar_titulo(
    titulo_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    try:
        titulo = estornar_baixa_titulo(db=db, tenant_id=current_user.tenant_id, titulo_id=titulo_id)
        return {"status": "ok", "id": str(titulo.id), "titulo_status": titulo.status}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/titulos/atualizar-vencidos")
def marcar_titulos_vencidos(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    atualizados = atualizar_titulos_vencidos(db=db, tenant_id=current_user.tenant_id)
    return {"status": "ok", "atualizados": atualizados}


@router.post("/movimentacoes/{mov_id}/conciliar")
def conciliar_movimentacao(
    mov_id: UUID,
    payload: ConciliarPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    try:
        return conciliar_movimento_com_titulo(
            db=db,
            tenant_id=current_user.tenant_id,
            mov_id=mov_id,
            titulo_id=payload.titulo_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/contratos")
def listar_contratos(
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    q = (
        db.query(FinanceiroContrato, Cliente.cliente)
        .join(Cliente, FinanceiroContrato.cliente_id == Cliente.id)
        .filter(FinanceiroContrato.tenant_id == current_user.tenant_id)
    )
    if status:
        q = q.filter(FinanceiroContrato.status == status)
    rows = q.order_by(Cliente.cliente.asc()).limit(300).all()
    return [
        {
            "id": str(c.id),
            "cliente_id": str(c.cliente_id),
            "cliente_nome": cli_nome,
            "origem": getattr(c, "origem", "omie") or "omie",
            "numero_contrato": c.numero_contrato or "-",
            "descricao": getattr(c, "descricao", None) or "",
            "valor_mensal": float(c.valor_mensal or 0),
            "dia_vencimento": c.dia_vencimento,
            "status": c.status,
        }
        for c, cli_nome in rows
    ]


@router.post("/contratos")
def criar_contrato(
    payload: ContratoCreate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    contrato = FinanceiroContrato(
        tenant_id=current_user.tenant_id,
        cliente_id=payload.cliente_id,
        origem=payload.origem,
        numero_contrato=payload.numero_contrato,
        descricao=payload.descricao,
        plano_conta_id=payload.plano_conta_id,
        valor_mensal=abs(payload.valor_mensal),
        dia_vencimento=payload.dia_vencimento,
        status="ativo",
        vigencia_inicio=payload.vigencia_inicio,
        vigencia_fim=payload.vigencia_fim,
        atualizado_em=agora_br(),
    )
    db.add(contrato)
    db.commit()
    db.refresh(contrato)
    return {"id": str(contrato.id), "status": contrato.status}


@router.post("/contratos/{contrato_id}/gerar-titulo")
def gerar_cobranca_contrato(
    contrato_id: UUID,
    payload: GerarTituloContratoPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    try:
        t = gerar_titulo_de_contrato(
            db=db,
            tenant_id=current_user.tenant_id,
            contrato_id=contrato_id,
            data_vencimento=payload.data_vencimento,
            numero_documento=payload.numero_documento,
        )
        return {"status": "ok", "titulo_id": str(t.id)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
