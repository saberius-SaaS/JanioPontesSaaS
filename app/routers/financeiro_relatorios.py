"""Router de Relatórios Gerenciais: Visão Consolidada, DRE Detalhada, Fluxo de Caixa e Aging."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.database import get_db
from app.models.financeiro_gerencial import (
    FinanceiroContaBancaria,
    FinanceiroMovimentacao,
    FinanceiroPlanoConta,
)
from app.services.financeiro.consultas_export_service import (
    consultar_lancamentos_unificados,
    exportar_consulta_csv,
    exportar_consulta_pdf,
    exportar_consulta_xlsx,
)
from app.services.financeiro.relatorios_avancados_service import (
    gerar_dre_comparativa_anual,
    obter_atencao_hoje_e_mes,
    obter_dre_drilldown,
)
from app.services.financeiro.dre_contabil_service import (
    exportar_dre_contabil_pdf,
    gerar_dre_contabil,
)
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
    base = obter_visao_consolidada(db=db, tenant_id=current_user.tenant_id)
    extra = obter_atencao_hoje_e_mes(db=db, tenant_id=current_user.tenant_id)
    return {**base, **extra}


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


@router.get("/dre-contabil")
def dre_contabil(
    data_inicio: date = Query(...),
    data_fim: date = Query(...),
    regime: str = Query("competencia", pattern="^(competencia|caixa)$"),
    ocultar_zeradas: bool = Query(default=True),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return gerar_dre_contabil(
        db=db,
        tenant_id=current_user.tenant_id,
        data_inicio=data_inicio,
        data_fim=data_fim,
        regime=regime,
        ocultar_zeradas=ocultar_zeradas,
    )


@router.get("/dre-contabil/pdf")
def dre_contabil_pdf(
    data_inicio: date = Query(...),
    data_fim: date = Query(...),
    regime: str = Query("competencia", pattern="^(competencia|caixa)$"),
    ocultar_zeradas: bool = Query(default=True),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    dados = gerar_dre_contabil(
        db=db,
        tenant_id=current_user.tenant_id,
        data_inicio=data_inicio,
        data_fim=data_fim,
        regime=regime,
        ocultar_zeradas=ocultar_zeradas,
    )
    try:
        conteudo = exportar_dre_contabil_pdf(dados)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return Response(
        content=conteudo,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="dre_contabil_{data_inicio}_{data_fim}.pdf"'},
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
    agrupamento: str = Query("diario", pattern="^(diario|mensal)$"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return gerar_fluxo_caixa(
        db=db,
        tenant_id=current_user.tenant_id,
        data_inicio=data_inicio,
        data_fim=data_fim,
        conta_bancaria_id=conta_bancaria_id,
        agrupamento=agrupamento,
    )


@router.get("/dre-comparativa")
def dre_comparativa(
    ano: int = Query(..., ge=2020, le=2100),
    regime: str = Query("competencia", pattern="^(competencia|caixa)$"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return gerar_dre_comparativa_anual(
        db=db,
        tenant_id=current_user.tenant_id,
        ano=ano,
        regime=regime,
    )


@router.get("/dre-drilldown")
def dre_drilldown(
    data_inicio: date = Query(...),
    data_fim: date = Query(...),
    plano_conta_id: Optional[UUID] = Query(default=None),
    regime: str = Query("competencia", pattern="^(competencia|caixa)$"),
    sem_classificacao: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return obter_dre_drilldown(
        db=db,
        tenant_id=current_user.tenant_id,
        data_inicio=data_inicio,
        data_fim=data_fim,
        plano_conta_id=plano_conta_id,
        regime=regime,
        sem_classificacao=sem_classificacao,
    )


@router.get("/consultas-unificadas")
def consultas_unificadas(
    escopo: str = Query("ambos", pattern="^(ambos|movimentacoes|titulos)$"),
    cliente_id: Optional[UUID] = Query(default=None),
    fornecedor_id: Optional[UUID] = Query(default=None),
    plano_conta_id: Optional[UUID] = Query(default=None),
    conta_bancaria_id: Optional[UUID] = Query(default=None),
    status: Optional[str] = Query(default=None),
    data_inicio: Optional[date] = Query(default=None),
    data_fim: Optional[date] = Query(default=None),
    busca: Optional[str] = Query(default=None),
    limit: int = Query(300, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return consultar_lancamentos_unificados(
        db=db,
        tenant_id=current_user.tenant_id,
        escopo=escopo,
        cliente_id=cliente_id,
        fornecedor_id=fornecedor_id,
        plano_conta_id=plano_conta_id,
        conta_bancaria_id=conta_bancaria_id,
        status=status,
        data_inicio=data_inicio,
        data_fim=data_fim,
        busca=busca,
        limit=limit,
    )


@router.get("/consultas-unificadas/exportar")
def exportar_consultas_unificadas(
    formato: str = Query("csv", pattern="^(csv|xlsx|pdf)$"),
    escopo: str = Query("ambos", pattern="^(ambos|movimentacoes|titulos)$"),
    cliente_id: Optional[UUID] = Query(default=None),
    fornecedor_id: Optional[UUID] = Query(default=None),
    plano_conta_id: Optional[UUID] = Query(default=None),
    conta_bancaria_id: Optional[UUID] = Query(default=None),
    status: Optional[str] = Query(default=None),
    data_inicio: Optional[date] = Query(default=None),
    data_fim: Optional[date] = Query(default=None),
    busca: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    resultado = consultar_lancamentos_unificados(
        db=db,
        tenant_id=current_user.tenant_id,
        escopo=escopo,
        cliente_id=cliente_id,
        fornecedor_id=fornecedor_id,
        plano_conta_id=plano_conta_id,
        conta_bancaria_id=conta_bancaria_id,
        status=status,
        data_inicio=data_inicio,
        data_fim=data_fim,
        busca=busca,
        limit=1000,
    )
    try:
        if formato == "xlsx":
            conteudo = exportar_consulta_xlsx(resultado)
            media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ext = "xlsx"
        elif formato == "pdf":
            conteudo = exportar_consulta_pdf(resultado)
            media = "application/pdf"
            ext = "pdf"
        else:
            conteudo = exportar_consulta_csv(resultado)
            media = "text/csv; charset=utf-8"
            ext = "csv"
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    return Response(
        content=conteudo,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="consulta_financeira.{ext}"'},
    )


@router.get("/aging")
def aging_inadimplencia(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    return gerar_aging_inadimplencia(db=db, tenant_id=current_user.tenant_id)


class DreLancamentoDCRequest(BaseModel):
    conta_bancaria_id: Optional[UUID] = None
    conta_debito_id: UUID
    conta_credito_id: UUID
    valor: Decimal = Field(..., gt=0)
    data: date
    descricao: str = Field(..., min_length=2, max_length=500)


@router.post("/dre-lancamento-dc")
def criar_dre_lancamento_dc(
    payload: DreLancamentoDCRequest,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Registra lançamento manual em partidas dobradas (Débito/Crédito) entre contas da DRE."""
    if payload.conta_debito_id == payload.conta_credito_id:
        raise HTTPException(
            status_code=400,
            detail="A conta de débito e a conta de crédito devem ser diferentes.",
        )

    tenant_id = current_user.tenant_id
    banco = None
    if payload.conta_bancaria_id is not None:
        banco = (
            db.query(FinanceiroContaBancaria)
            .filter(
                FinanceiroContaBancaria.id == payload.conta_bancaria_id,
                FinanceiroContaBancaria.tenant_id == tenant_id,
            )
            .first()
        )
        if not banco:
            raise HTTPException(status_code=404, detail="Conta bancária não encontrada.")
    banco_id = banco.id if banco else None

    debito = (
        db.query(FinanceiroPlanoConta)
        .filter(
            FinanceiroPlanoConta.id == payload.conta_debito_id,
            FinanceiroPlanoConta.tenant_id == tenant_id,
        )
        .first()
    )
    if not debito:
        raise HTTPException(status_code=404, detail="Conta de débito não encontrada.")

    credito = (
        db.query(FinanceiroPlanoConta)
        .filter(
            FinanceiroPlanoConta.id == payload.conta_credito_id,
            FinanceiroPlanoConta.tenant_id == tenant_id,
        )
        .first()
    )
    if not credito:
        raise HTTPException(status_code=404, detail="Conta de crédito não encontrada.")

    grupo_id = uuid4()
    desc_limpa = payload.descricao.strip()
    autor = getattr(current_user, "email", None) or getattr(current_user, "nome", None) or "admin"

    mov_debito = FinanceiroMovimentacao(
        tenant_id=tenant_id,
        conta_bancaria_id=banco_id,
        plano_conta_id=debito.id,
        origem="manual",
        tipo="saida",
        valor=payload.valor,
        data_competencia=payload.data,
        data_caixa=payload.data,
        descricao=f"[D] {desc_limpa}",
        transferencia_grupo_id=grupo_id,
        afeta_resultado=True,
        conciliado=True,
        criado_por=autor,
    )
    mov_credito = FinanceiroMovimentacao(
        tenant_id=tenant_id,
        conta_bancaria_id=banco_id,
        plano_conta_id=credito.id,
        origem="manual",
        tipo="entrada",
        valor=payload.valor,
        data_competencia=payload.data,
        data_caixa=payload.data,
        descricao=f"[C] {desc_limpa}",
        transferencia_grupo_id=grupo_id,
        afeta_resultado=True,
        conciliado=True,
        criado_por=autor,
    )

    db.add(mov_debito)
    db.add(mov_credito)
    db.commit()
    db.refresh(mov_debito)
    db.refresh(mov_credito)

    return {
        "ok": True,
        "transferencia_grupo_id": str(grupo_id),
        "debito_id": str(mov_debito.id),
        "credito_id": str(mov_credito.id),
        "valor": float(payload.valor),
    }
