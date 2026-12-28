"""
Rotas API do Simples Nacional (PGDAS-D) — Fase B / S3.
Operação padrão em DRY_RUN: audita, salva prévia e libera em lote apenas
apurações PRONTAS para transmissão no próprio Domínio.
"""
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_login
from app.database import get_db
from app.models.simples_apuracao import ApuracaoSimplesNacional
from app.models.usuario import Usuario
from app.schemas.simples_apuracao import (
    SimplesCalculoInput,
    SimplesLiberacaoLoteRequest,
    SimplesLiberacaoLoteResponse,
)
from app.services.dominio.simples import (
    buscar_fila_pendentes_skip_locked,
    calcular_simples_a_partir_do_dominio,
    liberar_lote_para_dominio,
    obter_modo_simples,
    processar_calculo_simples,
)

router = APIRouter(prefix="/api/dominio/simples", tags=["Simples Nacional (PGDAS-D)"])


def _serializar_apuracao(ap: ApuracaoSimplesNacional) -> Dict[str, Any]:
    return {
        "id": str(ap.id),
        "cliente_id": str(ap.cliente_id),
        "competencia": ap.competencia,
        "codi_emp": ap.codi_emp,
        "status": ap.status,
        "modo_execucao": ap.modo_execucao,
        "receita_bruta_mes": float(ap.receita_bruta_mes or 0),
        "rbt12": float(ap.rbt12 or 0),
        "folha_12m": float(ap.folha_12m or 0),
        "fator_r": float(ap.fator_r) if ap.fator_r is not None else None,
        "anexo_principal": ap.anexo_principal,
        "aliquota_efetiva": float(ap.aliquota_efetiva) if ap.aliquota_efetiva is not None else None,
        "das_calculado": float(ap.das_calculado or 0),
        "das_dominio": float(ap.das_dominio) if ap.das_dominio is not None else None,
        "diferenca_valor": float(ap.diferenca_valor) if ap.diferenca_valor is not None else None,
        "memoria_calculo": ap.memoria_calculo_json or [],
        "travas_auditoria": ap.travas_auditoria_json or [],
        "bloqueado_motivo": ap.bloqueado_motivo,
        "liberado_para_dominio": bool(ap.liberado_para_dominio),
        "aprovado_em": ap.aprovado_em.isoformat() if ap.aprovado_em else None,
    }


@router.get("/apuracoes")
async def listar_apuracoes_simples(
    competencia: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    status_filtro: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
) -> Dict[str, Any]:
    stmt = select(ApuracaoSimplesNacional).where(
        ApuracaoSimplesNacional.tenant_id == current_user.tenant_id
    )
    if competencia:
        stmt = stmt.where(ApuracaoSimplesNacional.competencia == competencia)
    if status_filtro:
        stmt = stmt.where(ApuracaoSimplesNacional.status == status_filtro.strip().upper())

    stmt = stmt.order_by(ApuracaoSimplesNacional.competencia.desc())
    rows: List[ApuracaoSimplesNacional] = list(db.execute(stmt).scalars().all())
    return {
        "modo_atual": obter_modo_simples(),
        "total": len(rows),
        "itens": [_serializar_apuracao(r) for r in rows],
    }


@router.get("/apuracoes/{cliente_id}")
async def obter_apuracao_cliente(
    cliente_id: UUID,
    competencia: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
) -> Dict[str, Any]:
    stmt = select(ApuracaoSimplesNacional).where(
        ApuracaoSimplesNacional.tenant_id == current_user.tenant_id,
        ApuracaoSimplesNacional.cliente_id == cliente_id,
        ApuracaoSimplesNacional.competencia == competencia,
    )
    ap = db.execute(stmt).scalar_one_or_none()
    if ap is None or not ap.liberado_para_dominio:
        from app.models.dominio import DominioApuracaoFiscal, DominioFiscalResumoTributario

        ano, mes = competencia.split("-", 1)
        comp_vars = [competencia, f"{mes}/{ano}"]
        tem_resumo = db.execute(
            select(DominioFiscalResumoTributario.id).where(
                DominioFiscalResumoTributario.tenant_id == current_user.tenant_id,
                DominioFiscalResumoTributario.cliente_id == cliente_id,
                DominioFiscalResumoTributario.competencia.in_(comp_vars),
            ).limit(1)
        ).first()
        tem_apuracao = db.execute(
            select(DominioApuracaoFiscal.id).where(
                DominioApuracaoFiscal.tenant_id == current_user.tenant_id,
                DominioApuracaoFiscal.cliente_id == cliente_id,
                DominioApuracaoFiscal.competencia.in_(comp_vars),
            ).limit(1)
        ).first()
        if tem_resumo or tem_apuracao:
            ap = calcular_simples_a_partir_do_dominio(
                db=db,
                tenant_id=current_user.tenant_id,
                cliente_id=cliente_id,
                competencia=competencia,
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Apuração do Simples Nacional não encontrada para este cliente e competência.",
            )
    return _serializar_apuracao(ap)


@router.post("/calcular")
async def calcular_e_salvar_apuracao(
    payload: SimplesCalculoInput,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
) -> Dict[str, Any]:
    ap = processar_calculo_simples(
        db=db,
        tenant_id=current_user.tenant_id,
        payload=payload,
    )
    return _serializar_apuracao(ap)


@router.post("/calcular-auto/{cliente_id}")
async def calcular_simples_auto(
    cliente_id: UUID,
    competencia: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
) -> Dict[str, Any]:
    """Gera a prévia do PGDAS-D automaticamente a partir dos dados já ingeridos do Domínio."""
    ap = calcular_simples_a_partir_do_dominio(
        db=db,
        tenant_id=current_user.tenant_id,
        cliente_id=cliente_id,
        competencia=competencia,
    )
    return _serializar_apuracao(ap)


@router.post("/liberar-lote", response_model=SimplesLiberacaoLoteResponse)
async def liberar_apuracoes_lote(
    payload: SimplesLiberacaoLoteRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
) -> SimplesLiberacaoLoteResponse:
    return liberar_lote_para_dominio(
        db=db,
        tenant_id=current_user.tenant_id,
        apuracao_ids=payload.apuracao_ids,
        usuario_id=current_user.id,
    )


@router.post("/processar-fila")
async def consultar_fila_pendentes(
    competencia: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    limite: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
) -> Dict[str, Any]:
    pendentes = buscar_fila_pendentes_skip_locked(
        db=db,
        tenant_id=current_user.tenant_id,
        competencia=competencia,
        limite=limite,
    )
    return {
        "modo_atual": obter_modo_simples(),
        "total_reservado": len(pendentes),
        "ids": [str(p.id) for p in pendentes],
    }
