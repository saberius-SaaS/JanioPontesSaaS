"""Router do Painel Financeiro Gerencial (acesso estrito a ADMINs)."""
import logging
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.database import SessionLocal, get_db

log = logging.getLogger(__name__)
from app.models.financeiro import (
    FinanceiroContrato,
    FinanceiroTitulo,
    OmieClienteVinculo,
    OmieSyncLog,
    OmieWebhookLog,
)
from app.services.omie.client import OmieAPIError
from app.services.omie.sync_service import OmieSyncService
from app.services.omie.sync_contratos_titulos import OmieContratosTitulosSync
from app.services.omie.sync_nfse import OmieNFSeSync

router = APIRouter(tags=["Financeiro Admin"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/financeiro", response_class=HTMLResponse)
async def painel_financeiro(
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Renderiza o Painel Financeiro Gerencial exclusivo para ADMINs."""
    tenant_id = current_user.tenant_id

    total_vinculos = (
        db.query(func.count(OmieClienteVinculo.id))
        .filter(OmieClienteVinculo.tenant_id == tenant_id)
        .scalar()
        or 0
    )
    contratos_ativos = (
        db.query(func.count(FinanceiroContrato.id))
        .filter(
            FinanceiroContrato.tenant_id == tenant_id,
            FinanceiroContrato.status == "ativo",
        )
        .scalar()
        or 0
    )
    titulos_abertos = (
        db.query(func.count(FinanceiroTitulo.id))
        .filter(
            FinanceiroTitulo.tenant_id == tenant_id,
            FinanceiroTitulo.status == "aberto",
        )
        .scalar()
        or 0
    )
    titulos_vencidos = (
        db.query(func.count(FinanceiroTitulo.id))
        .filter(
            FinanceiroTitulo.tenant_id == tenant_id,
            FinanceiroTitulo.status == "vencido",
        )
        .scalar()
        or 0
    )

    sync_logs = (
        db.query(OmieSyncLog)
        .filter(OmieSyncLog.tenant_id == tenant_id)
        .order_by(OmieSyncLog.executado_em.desc())
        .limit(10)
        .all()
    )
    webhook_logs = (
        db.query(OmieWebhookLog)
        .order_by(OmieWebhookLog.recebido_em.desc())
        .limit(10)
        .all()
    )

    return templates.TemplateResponse(
        request=request,
        name="financeiro_admin.html",
        context={
            "user": current_user,
            "current_user": current_user,
            "total_vinculos": total_vinculos,
            "contratos_ativos": contratos_ativos,
            "titulos_abertos": titulos_abertos,
            "titulos_vencidos": titulos_vencidos,
            "sync_logs": sync_logs,
            "webhook_logs": webhook_logs,
        },
    )


@router.post("/api/financeiro/omie/sincronizar-clientes")
async def sincronizar_clientes_omie(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Dispara sincronização de vínculo de clientes (SaaS <-> Omie) por CNPJ/CPF."""
    service = OmieSyncService()
    try:
        resultado = await service.vincular_clientes_por_documento(
            db=db,
            tenant_id=current_user.tenant_id,
            executado_por=current_user.email,
        )
        return {"status": "ok", **resultado}
    except OmieAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


class VincularManualPayload(BaseModel):
    codigo_cliente_omie: str
    cnpj_cpf: str = ""
    cliente_id: UUID


@router.get("/api/financeiro/omie/clientes-nao-vinculados")
async def listar_omie_nao_vinculados(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista clientes ativos da Omie ainda não vinculados ao SaaS para diagnóstico e conciliação."""
    service = OmieSyncService()
    try:
        return await service.listar_nao_vinculados(db=db, tenant_id=current_user.tenant_id)
    except OmieAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/api/financeiro/omie/vincular-manual")
def vincular_omie_manual(
    payload: VincularManualPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Vincula manualmente um cliente Omie a um cliente existente do SaaS."""
    service = OmieSyncService()
    try:
        res = service.vincular_cliente_manual(
            db=db,
            tenant_id=current_user.tenant_id,
            codigo_cliente_omie=payload.codigo_cliente_omie,
            cnpj_cpf=payload.cnpj_cpf,
            cliente_id=payload.cliente_id,
        )
        return {"status": "ok", **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


async def _executar_sync_nfse_bg(tenant_id, executado_por: str) -> None:
    db_bg = SessionLocal()
    db_bg.info["bypass_rls"] = True
    try:
        service = OmieNFSeSync()
        await service.sincronizar_nfse(
            db=db_bg,
            tenant_id=tenant_id,
            executado_por=executado_por,
        )
    except Exception as exc:
        log.error(f"[OMIE] Falha na sincronização de NFS-e em background: {exc}")
    finally:
        db_bg.close()


@router.post("/api/financeiro/omie/sincronizar-nfse")
async def sincronizar_nfse_omie(
    background_tasks: BackgroundTasks,
    current_user: models.Usuario = Depends(require_admin),
):
    """Dispara sincronização de NFS-e emitidas na Omie em segundo plano."""
    background_tasks.add_task(
        _executar_sync_nfse_bg,
        current_user.tenant_id,
        current_user.email,
    )
    return {
        "status": "em_andamento",
        "mensagem": "Sincronização de NFS-e iniciada em segundo plano. Acompanhe na Auditoria de Sincronizações.",
    }


class VincularManualPayload(BaseModel):
    codigo_cliente_omie: str
    cnpj_cpf: str = ""
    cliente_id: UUID


@router.get("/api/financeiro/omie/clientes-nao-vinculados")
async def listar_omie_nao_vinculados(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista clientes ativos da Omie ainda não vinculados ao SaaS para diagnóstico e conciliação."""
    service = OmieSyncService()
    try:
        return await service.listar_nao_vinculados(db=db, tenant_id=current_user.tenant_id)
    except OmieAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/api/financeiro/omie/vincular-manual")
def vincular_omie_manual(
    payload: VincularManualPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Vincula manualmente um cliente Omie a um cliente existente do SaaS."""
    service = OmieSyncService()
    try:
        res = service.vincular_cliente_manual(
            db=db,
            tenant_id=current_user.tenant_id,
            codigo_cliente_omie=payload.codigo_cliente_omie,
            cnpj_cpf=payload.cnpj_cpf,
            cliente_id=payload.cliente_id,
        )
        return {"status": "ok", **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/financeiro/omie/sincronizar-contratos")
async def sincronizar_contratos_omie(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Dispara sincronização de contratos de serviço da Omie."""
    service = OmieContratosTitulosSync()
    try:
        resultado = await service.sincronizar_contratos(
            db=db,
            tenant_id=current_user.tenant_id,
            executado_por=current_user.email,
        )
        return {"status": "ok", **resultado}
    except OmieAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


class VincularManualPayload(BaseModel):
    codigo_cliente_omie: str
    cnpj_cpf: str = ""
    cliente_id: UUID


@router.get("/api/financeiro/omie/clientes-nao-vinculados")
async def listar_omie_nao_vinculados(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista clientes ativos da Omie ainda não vinculados ao SaaS para diagnóstico e conciliação."""
    service = OmieSyncService()
    try:
        return await service.listar_nao_vinculados(db=db, tenant_id=current_user.tenant_id)
    except OmieAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/api/financeiro/omie/vincular-manual")
def vincular_omie_manual(
    payload: VincularManualPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Vincula manualmente um cliente Omie a um cliente existente do SaaS."""
    service = OmieSyncService()
    try:
        res = service.vincular_cliente_manual(
            db=db,
            tenant_id=current_user.tenant_id,
            codigo_cliente_omie=payload.codigo_cliente_omie,
            cnpj_cpf=payload.cnpj_cpf,
            cliente_id=payload.cliente_id,
        )
        return {"status": "ok", **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


async def _executar_sync_nfse_bg(tenant_id, executado_por: str) -> None:
    db_bg = SessionLocal()
    db_bg.info["bypass_rls"] = True
    try:
        service = OmieNFSeSync()
        await service.sincronizar_nfse(
            db=db_bg,
            tenant_id=tenant_id,
            executado_por=executado_por,
        )
    except Exception as exc:
        log.error(f"[OMIE] Falha na sincronização de NFS-e em background: {exc}")
    finally:
        db_bg.close()


@router.post("/api/financeiro/omie/sincronizar-nfse")
async def sincronizar_nfse_omie(
    background_tasks: BackgroundTasks,
    current_user: models.Usuario = Depends(require_admin),
):
    """Dispara sincronização de NFS-e emitidas na Omie em segundo plano."""
    background_tasks.add_task(
        _executar_sync_nfse_bg,
        current_user.tenant_id,
        current_user.email,
    )
    return {
        "status": "em_andamento",
        "mensagem": "Sincronização de NFS-e iniciada em segundo plano. Acompanhe na Auditoria de Sincronizações.",
    }


class VincularManualPayload(BaseModel):
    codigo_cliente_omie: str
    cnpj_cpf: str = ""
    cliente_id: UUID


@router.get("/api/financeiro/omie/clientes-nao-vinculados")
async def listar_omie_nao_vinculados(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista clientes ativos da Omie ainda não vinculados ao SaaS para diagnóstico e conciliação."""
    service = OmieSyncService()
    try:
        return await service.listar_nao_vinculados(db=db, tenant_id=current_user.tenant_id)
    except OmieAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/api/financeiro/omie/vincular-manual")
def vincular_omie_manual(
    payload: VincularManualPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Vincula manualmente um cliente Omie a um cliente existente do SaaS."""
    service = OmieSyncService()
    try:
        res = service.vincular_cliente_manual(
            db=db,
            tenant_id=current_user.tenant_id,
            codigo_cliente_omie=payload.codigo_cliente_omie,
            cnpj_cpf=payload.cnpj_cpf,
            cliente_id=payload.cliente_id,
        )
        return {"status": "ok", **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


async def _executar_sync_titulos_bg(tenant_id, executado_por: str) -> None:
    db_bg = SessionLocal()
    db_bg.info["bypass_rls"] = True
    try:
        service = OmieContratosTitulosSync()
        await service.sincronizar_titulos(
            db=db_bg,
            tenant_id=tenant_id,
            executado_por=executado_por,
        )
    except Exception as exc:
        log.error(f"[OMIE] Falha na sincronização de títulos em background: {exc}")
    finally:
        db_bg.close()


@router.post("/api/financeiro/omie/sincronizar-titulos")
async def sincronizar_titulos_omie(
    background_tasks: BackgroundTasks,
    current_user: models.Usuario = Depends(require_admin),
):
    """Dispara sincronização de contas a receber (títulos) da Omie em segundo plano."""
    background_tasks.add_task(
        _executar_sync_titulos_bg,
        current_user.tenant_id,
        current_user.email,
    )
    return {
        "status": "em_andamento",
        "mensagem": "Sincronização de títulos iniciada em segundo plano. Acompanhe na Auditoria de Sincronizações.",
    }


async def _executar_sync_nfse_bg(tenant_id, executado_por: str) -> None:
    db_bg = SessionLocal()
    db_bg.info["bypass_rls"] = True
    try:
        service = OmieNFSeSync()
        await service.sincronizar_nfse(
            db=db_bg,
            tenant_id=tenant_id,
            executado_por=executado_por,
        )
    except Exception as exc:
        log.error(f"[OMIE] Falha na sincronização de NFS-e em background: {exc}")
    finally:
        db_bg.close()


@router.post("/api/financeiro/omie/sincronizar-nfse")
async def sincronizar_nfse_omie(
    background_tasks: BackgroundTasks,
    current_user: models.Usuario = Depends(require_admin),
):
    """Dispara sincronização de NFS-e emitidas na Omie em segundo plano."""
    background_tasks.add_task(
        _executar_sync_nfse_bg,
        current_user.tenant_id,
        current_user.email,
    )
    return {
        "status": "em_andamento",
        "mensagem": "Sincronização de NFS-e iniciada em segundo plano. Acompanhe na Auditoria de Sincronizações.",
    }


class VincularManualPayload(BaseModel):
    codigo_cliente_omie: str
    cnpj_cpf: str = ""
    cliente_id: UUID


@router.get("/api/financeiro/omie/clientes-nao-vinculados")
async def listar_omie_nao_vinculados(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista clientes ativos da Omie ainda não vinculados ao SaaS para diagnóstico e conciliação."""
    service = OmieSyncService()
    try:
        return await service.listar_nao_vinculados(db=db, tenant_id=current_user.tenant_id)
    except OmieAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/api/financeiro/omie/vincular-manual")
def vincular_omie_manual(
    payload: VincularManualPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Vincula manualmente um cliente Omie a um cliente existente do SaaS."""
    service = OmieSyncService()
    try:
        res = service.vincular_cliente_manual(
            db=db,
            tenant_id=current_user.tenant_id,
            codigo_cliente_omie=payload.codigo_cliente_omie,
            cnpj_cpf=payload.cnpj_cpf,
            cliente_id=payload.cliente_id,
        )
        return {"status": "ok", **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
