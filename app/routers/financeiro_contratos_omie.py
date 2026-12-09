"""Router de Contratos Bidirecionais (SaaS <-> Omie), Faturamento Recorrente e Boletos Omie."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.database import get_db
from app.routers.financeiro_depara import validar_conta_analitica
from app.services.omie.client import OmieAPIError
from app.services.omie.contratos_billing_service import OmieContratosBillingService

router = APIRouter(prefix="/api/financeiro/gerencial", tags=["Financeiro Contratos Omie"])


class ContratoIntegradoCreate(BaseModel):
    cliente_id: UUID
    numero_contrato: Optional[str] = None
    descricao: Optional[str] = None
    plano_conta_id: Optional[UUID] = None
    valor_mensal: Decimal
    dia_vencimento: int = 10
    vigencia_inicio: Optional[date] = None
    vigencia_fim: Optional[date] = None
    enviar_omie: bool = True
    codigo_categoria_omie: Optional[str] = None


class ContratoUpdatePayload(BaseModel):
    numero_contrato: Optional[str] = None
    descricao: Optional[str] = None
    plano_conta_id: Optional[UUID] = None
    valor_mensal: Optional[Decimal] = None
    dia_vencimento: Optional[int] = None
    status: Optional[str] = None
    vigencia_inicio: Optional[date] = None
    vigencia_fim: Optional[date] = None
    enviar_omie: bool = True


class FaturarCompetenciaPayload(BaseModel):
    ano: int
    mes: int
    contrato_ids: Optional[List[UUID]] = None
    enviar_omie: bool = True


@router.post("/contratos/integrado")
async def criar_contrato_integrado(
    payload: ContratoIntegradoCreate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    if payload.plano_conta_id:
        validar_conta_analitica(db, current_user.tenant_id, payload.plano_conta_id)
    service = OmieContratosBillingService()
    try:
        ctr = await service.criar_contrato(
            db=db,
            tenant_id=current_user.tenant_id,
            cliente_id=payload.cliente_id,
            valor_mensal=payload.valor_mensal,
            dia_vencimento=payload.dia_vencimento,
            numero_contrato=payload.numero_contrato,
            descricao=payload.descricao,
            plano_conta_id=payload.plano_conta_id,
            vigencia_inicio=payload.vigencia_inicio,
            vigencia_fim=payload.vigencia_fim,
            enviar_omie=payload.enviar_omie,
            codigo_categoria_omie=payload.codigo_categoria_omie,
        )
        return {
            "id": str(ctr.id),
            "codigo_contrato_omie": ctr.codigo_contrato_omie,
            "origem": ctr.origem,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OmieAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.put("/contratos/{contrato_id}")
async def atualizar_contrato_integrado(
    contrato_id: UUID,
    payload: ContratoUpdatePayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    if payload.plano_conta_id:
        validar_conta_analitica(db, current_user.tenant_id, payload.plano_conta_id)
    service = OmieContratosBillingService()
    try:
        ctr = await service.atualizar_contrato(
            db=db,
            tenant_id=current_user.tenant_id,
            contrato_id=contrato_id,
            dados=payload.model_dump(exclude={"enviar_omie"}, exclude_unset=True),
            enviar_omie=payload.enviar_omie,
        )
        return {"status": "ok", "id": str(ctr.id), "contrato_status": ctr.status}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OmieAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/contratos/faturar-competencia")
async def faturar_competencia_contratos(
    payload: FaturarCompetenciaPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    if not (1 <= payload.mes <= 12) or payload.ano < 2020:
        raise HTTPException(status_code=400, detail="Competência mês/ano inválida.")
    service = OmieContratosBillingService()
    res = await service.faturar_competencia(
        db=db,
        tenant_id=current_user.tenant_id,
        ano=payload.ano,
        mes=payload.mes,
        contrato_ids=payload.contrato_ids,
        enviar_omie=payload.enviar_omie,
        executado_por=current_user.email,
    )
    return {"status": "ok", **res}


@router.post("/titulos/{titulo_id}/boleto-omie")
async def obter_boleto_omie(
    titulo_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    service = OmieContratosBillingService()
    try:
        res = await service.obter_boleto_omie_titulo(
            db=db,
            tenant_id=current_user.tenant_id,
            titulo_id=titulo_id,
        )
        return {"status": "ok", **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OmieAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
