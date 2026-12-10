"""Router da camada gerencial financeira: Contas Bancárias, Plano de Contas e DRE (ADMIN)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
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
    FinanceiroMovimentacaoClassificacao,
    FinanceiroPlanoConta,
)
from app.routers.financeiro_depara import validar_conta_analitica
from app.services.financeiro.ofx_importer import importar_ofx_para_conta
from app.services.financeiro.plano_contas_importer import importar_plano_contas

router = APIRouter(prefix="/api/financeiro/gerencial", tags=["Financeiro Gerencial"])


class ContaBancariaCreate(BaseModel):
    nome: str
    banco_codigo: Optional[str] = None
    agencia: Optional[str] = None
    conta: Optional[str] = None
    codigo_conta_omie: Optional[str] = None
    tipo: str = "corrente"
    saldo_inicial: Decimal = Decimal("0.00")
    saldo_inicial_data: Optional[date] = None


class ContaBancariaUpdate(BaseModel):
    nome: str
    banco_codigo: Optional[str] = None
    agencia: Optional[str] = None
    conta: Optional[str] = None
    codigo_conta_omie: Optional[str] = None
    tipo: str = "corrente"
    saldo_inicial: Decimal = Decimal("0.00")
    saldo_inicial_data: Optional[date] = None
    ativa: bool = True


class PlanoContaCreate(BaseModel):
    codigo: str
    tradutor: Optional[str] = None
    nome: str
    tipo: str  # receita, deducao, custo, despesa, imposto, resultado
    natureza: str = "devedora"
    acumulador: Optional[str] = None
    conta_pai_id: Optional[UUID] = None
    aceita_lancamento: bool = True


class PlanoContaUpdate(BaseModel):
    codigo: str
    tradutor: Optional[str] = None
    nome: str
    tipo: str
    natureza: str = "devedora"
    acumulador: Optional[str] = None
    aceita_lancamento: bool = True
    ativa: bool = True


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
            "codigo_conta_omie": getattr(c, "codigo_conta_omie", None),
            "tipo": c.tipo,
            "saldo_inicial": float(c.saldo_inicial or 0),
            "saldo_inicial_data": c.saldo_inicial_data.isoformat() if getattr(c, "saldo_inicial_data", None) else None,
            "ativa": c.ativa,
        }
        for c in contas
    ]


@router.get("/omie/contas-correntes")
async def listar_contas_correntes_omie(
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista contas correntes ativas da Omie para vincular à conta bancária do SaaS."""
    from app.services.omie.client import OmieAPIError, OmieClient

    try:
        resp = await OmieClient().listar_contas_correntes(pagina=1, registros_por_pagina=50)
        contas = resp.get("ListarContasCorrentes") or resp.get("conta_corrente_cadastro") or []
        return [
            {
                "codigo_conta_omie": str(c.get("nCodCC") or ""),
                "descricao": c.get("descricao") or c.get("cDescricao") or f"Conta Omie {c.get('nCodCC')}",
                "banco": str(c.get("codigo_banco") or ""),
                "agencia": str(c.get("codigo_agencia") or ""),
                "numero_conta": str(c.get("numero_conta_corrente") or ""),
                "inativa": str(c.get("inativo") or "N").upper() == "S",
            }
            for c in contas
            if c.get("nCodCC")
        ]
    except OmieAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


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
        codigo_conta_omie=payload.codigo_conta_omie.strip() if payload.codigo_conta_omie else None,
        tipo=payload.tipo,
        saldo_inicial=payload.saldo_inicial,
        saldo_inicial_data=payload.saldo_inicial_data,
        ativa=True,
        atualizado_em=agora_br(),
    )
    db.add(conta)
    db.commit()
    db.refresh(conta)
    return {"id": str(conta.id), "nome": conta.nome}


@router.put("/contas-bancarias/{conta_id}")
def atualizar_conta_bancaria(
    conta_id: UUID,
    payload: ContaBancariaUpdate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    conta = (
        db.query(FinanceiroContaBancaria)
        .filter(
            FinanceiroContaBancaria.id == conta_id,
            FinanceiroContaBancaria.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if not conta:
        raise HTTPException(status_code=404, detail="Conta bancária não encontrada.")
    conta.nome = payload.nome.strip()
    conta.banco_codigo = payload.banco_codigo
    conta.agencia = payload.agencia
    conta.conta = payload.conta
    conta.codigo_conta_omie = payload.codigo_conta_omie.strip() if payload.codigo_conta_omie else None
    conta.tipo = payload.tipo
    conta.saldo_inicial = payload.saldo_inicial
    conta.saldo_inicial_data = payload.saldo_inicial_data
    conta.ativa = payload.ativa
    conta.atualizado_em = agora_br()
    db.commit()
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
            "tradutor": c.tradutor,
            "nome": c.nome,
            "tipo": c.tipo,
            "natureza": c.natureza,
            "acumulador": c.acumulador,
            "aceita_lancamento": c.aceita_lancamento,
            "ativa": c.ativa,
        }
        for c in contas
    ]


TIPOS_PLANO_CONTAS_VALIDOS = (
    "receita",
    "deducao",
    "custo",
    "despesa",
    "imposto",
    "resultado",
    "ativo",
    "passivo",
    "patrimonio",
    "transferencia",
)


@router.post("/plano-contas")
def criar_plano_conta(
    payload: PlanoContaCreate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    if payload.tipo not in TIPOS_PLANO_CONTAS_VALIDOS:
        raise HTTPException(status_code=400, detail="Tipo de conta inválido.")
    conta = FinanceiroPlanoConta(
        tenant_id=current_user.tenant_id,
        codigo=payload.codigo.strip(),
        tradutor=payload.tradutor.strip() if payload.tradutor else None,
        nome=payload.nome.strip(),
        tipo=payload.tipo,
        natureza=payload.natureza,
        acumulador=payload.acumulador.strip() if payload.acumulador else None,
        conta_pai_id=payload.conta_pai_id,
        aceita_lancamento=payload.aceita_lancamento,
        ativa=True,
        atualizado_em=agora_br(),
    )
    db.add(conta)
    db.commit()
    db.refresh(conta)
    return {"id": str(conta.id), "codigo": conta.codigo, "nome": conta.nome}


@router.put("/plano-contas/{conta_id}")
def atualizar_plano_conta(
    conta_id: UUID,
    payload: PlanoContaUpdate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    if payload.tipo not in TIPOS_PLANO_CONTAS_VALIDOS:
        raise HTTPException(status_code=400, detail="Tipo de conta inválido.")
    conta = (
        db.query(FinanceiroPlanoConta)
        .filter(
            FinanceiroPlanoConta.id == conta_id,
            FinanceiroPlanoConta.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if not conta:
        raise HTTPException(status_code=404, detail="Conta do plano não encontrada.")
    conta.codigo = payload.codigo.strip()
    conta.tradutor = payload.tradutor.strip() if payload.tradutor else None
    conta.nome = payload.nome.strip()
    conta.tipo = payload.tipo
    conta.natureza = payload.natureza
    conta.acumulador = payload.acumulador.strip() if payload.acumulador else None
    conta.aceita_lancamento = payload.aceita_lancamento
    conta.ativa = payload.ativa
    conta.atualizado_em = agora_br()
    db.commit()
    return {"id": str(conta.id), "codigo": conta.codigo, "nome": conta.nome}


@router.post("/plano-contas/importar")
async def importar_plano_contas_arquivo(
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    conteudo = await arquivo.read()
    try:
        resumo = importar_plano_contas(
            db=db,
            tenant_id=current_user.tenant_id,
            conteudo=conteudo,
            filename=arquivo.filename or "plano.csv",
        )
        return {"status": "ok", **resumo}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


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
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            campo_data >= data_inicio,
            campo_data <= data_fim,
        )
        .group_by(FinanceiroPlanoConta.tipo)
        .all()
    )
    nao_classificadas = (
        db.query(func.count(FinanceiroMovimentacao.id))
        .filter(
            FinanceiroMovimentacao.tenant_id == current_user.tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            FinanceiroMovimentacao.plano_conta_id.is_(None),
            campo_data >= data_inicio,
            campo_data <= data_fim,
        )
        .scalar()
        or 0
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
        "nao_classificadas": int(nao_classificadas),
    }


class MovimentacaoCreate(BaseModel):
    conta_bancaria_id: UUID
    plano_conta_id: Optional[UUID] = None
    tipo: str  # entrada | saida
    valor: Decimal
    data_competencia: date
    data_caixa: Optional[date] = None
    descricao: str


class ClassificarMovimentacao(BaseModel):
    plano_conta_id: UUID


@router.get("/movimentacoes")
def listar_movimentacoes(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    movs = (
        db.query(FinanceiroMovimentacao)
        .filter(FinanceiroMovimentacao.tenant_id == current_user.tenant_id)
        .order_by(FinanceiroMovimentacao.data_competencia.desc(), FinanceiroMovimentacao.criado_em.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": str(m.id),
            "conta_bancaria_id": str(m.conta_bancaria_id),
            "plano_conta_id": str(m.plano_conta_id) if m.plano_conta_id else None,
            "origem": m.origem,
            "tipo": m.tipo,
            "valor": float(m.valor or 0),
            "data_competencia": m.data_competencia.isoformat(),
            "descricao": m.descricao,
            "conciliado": m.conciliado,
        }
        for m in movs
    ]


@router.post("/movimentacoes")
def criar_movimentacao(
    payload: MovimentacaoCreate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    if payload.tipo not in ("entrada", "saida"):
        raise HTTPException(status_code=400, detail="Tipo deve ser 'entrada' ou 'saida'.")
    if payload.plano_conta_id:
        validar_conta_analitica(db, current_user.tenant_id, payload.plano_conta_id)
    mov = FinanceiroMovimentacao(
        tenant_id=current_user.tenant_id,
        conta_bancaria_id=payload.conta_bancaria_id,
        plano_conta_id=payload.plano_conta_id,
        origem="manual",
        tipo=payload.tipo,
        valor=abs(payload.valor),
        data_competencia=payload.data_competencia,
        data_caixa=payload.data_caixa or payload.data_competencia,
        descricao=payload.descricao.strip(),
        conciliado=True,
        criado_por=current_user.email,
        criado_em=agora_br(),
    )
    db.add(mov)
    db.commit()
    db.refresh(mov)
    return {"id": str(mov.id), "descricao": mov.descricao}


@router.patch("/movimentacoes/{mov_id}/classificar")
def classificar_movimentacao(
    mov_id: UUID,
    payload: ClassificarMovimentacao,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    mov = (
        db.query(FinanceiroMovimentacao)
        .filter(
            FinanceiroMovimentacao.id == mov_id,
            FinanceiroMovimentacao.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if not mov:
        raise HTTPException(status_code=404, detail="Movimentação não encontrada.")
    validar_conta_analitica(db, current_user.tenant_id, payload.plano_conta_id)
    db.query(FinanceiroMovimentacaoClassificacao).filter(
        FinanceiroMovimentacaoClassificacao.movimentacao_id == mov.id,
        FinanceiroMovimentacaoClassificacao.tenant_id == current_user.tenant_id,
    ).delete(synchronize_session=False)
    mov.plano_conta_id = payload.plano_conta_id
    db.commit()
    return {"status": "ok"}


@router.post("/importar-ofx")
async def importar_extrato_ofx_gerencial(
    conta_bancaria_id: UUID = Form(...),
    plano_conta_id: Optional[UUID] = Form(default=None),
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    conteudo = await arquivo.read()
    total = importar_ofx_para_conta(
        db=db,
        tenant_id=current_user.tenant_id,
        conta_bancaria_id=conta_bancaria_id,
        conteudo_bytes=conteudo,
        criado_por=current_user.email,
        plano_conta_id=plano_conta_id,
    )
    return {"status": "ok", "importadas": total}
