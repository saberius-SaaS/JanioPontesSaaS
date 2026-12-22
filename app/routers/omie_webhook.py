"""Webhook receiver com processamento real em segundo plano para eventos da Omie."""
from __future__ import annotations

import hmac
import json
import logging
from datetime import timedelta
from typing import Any, Dict, Optional
from uuid import UUID
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.timezone import agora_br, hoje_br
from app.database import SessionLocal, get_db
from app.models.financeiro import OmieClienteVinculo, OmieWebhookLog
from app.models.financeiro_gerencial import FinanceiroContaBancaria

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/webhooks", tags=["Webhooks Omie"])


def _resolver_tenant_webhook(db: Session) -> Optional[UUID]:
    conta = (
        db.query(FinanceiroContaBancaria.tenant_id)
        .filter(
            FinanceiroContaBancaria.ativa.is_(True),
            FinanceiroContaBancaria.codigo_conta_omie.isnot(None),
        )
        .first()
    )
    if conta:
        return conta[0]
    vinc = db.query(OmieClienteVinculo.tenant_id).first()
    return vinc[0] if vinc else None


async def _processar_evento_omie_bg(log_id: UUID, evento: str) -> None:
    from app.services.omie.sync_contratos_titulos import OmieContratosTitulosSync
    from app.services.omie.sync_movimentos import OmieMovimentosSync
    from app.services.omie.sync_nfse import OmieNFSeSync

    db_bg = SessionLocal()
    db_bg.info["bypass_rls"] = True
    try:
        reg = db_bg.query(OmieWebhookLog).filter(OmieWebhookLog.id == log_id).first()
        tenant_id = _resolver_tenant_webhook(db_bg)
        if not tenant_id:
            if reg:
                reg.erro = "Nenhum tenant vinculado à Omie encontrado."
                db_bg.commit()
            return

        ev_low = (evento or "").lower()
        if "nfse" in ev_low or "nota" in ev_low:
            await OmieNFSeSync().sincronizar_nfse(db=db_bg, tenant_id=tenant_id, executado_por="webhook")
        elif "contrato" in ev_low:
            await OmieContratosTitulosSync().sincronizar_contratos(db=db_bg, tenant_id=tenant_id, executado_por="webhook")
            await OmieContratosTitulosSync().sincronizar_titulos(db=db_bg, tenant_id=tenant_id, executado_por="webhook")
        else:
            await OmieContratosTitulosSync().sincronizar_titulos(db=db_bg, tenant_id=tenant_id, executado_por="webhook")
            data_rec = (hoje_br() - timedelta(days=3)).strftime("%d/%m/%Y")
            try:
                await OmieMovimentosSync().sincronizar_movimentos(
                    db=db_bg,
                    tenant_id=tenant_id,
                    executado_por="webhook",
                    data_inicio=data_rec,
                )
            except ValueError:
                pass

        if reg:
            reg.tenant_id = tenant_id
            reg.processado = True
            db_bg.commit()
    except Exception as exc:
        log.error(f"[OMIE WEBHOOK] Erro ao processar evento '{evento}': {exc}")
        reg = db_bg.query(OmieWebhookLog).filter(OmieWebhookLog.id == log_id).first()
        if reg:
            reg.erro = str(exc)[:1000]
            db_bg.commit()
    finally:
        db_bg.close()


@router.post("/omie", status_code=status.HTTP_200_OK)
async def receber_webhook_omie(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    x_omie_token: Optional[str] = Header(default=None, alias="X-Omie-Token"),
):
    """Recebe notificações da Omie e dispara atualização assíncrona real dos dados locais."""
    expected_token = settings.OMIE_WEBHOOK_TOKEN
    if expected_token:
        if not x_omie_token or not hmac.compare_digest(x_omie_token, expected_token):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token de webhook Omie inválido.",
            )
    else:
        log.warning("[OMIE WEBHOOK][SEC-018][LOG-ONLY] OMIE_WEBHOOK_TOKEN não configurado em ambiente.")

    try:
        payload: Dict[str, Any] = await request.json()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payload JSON inválido.",
        )

    evento = str(payload.get("topic") or payload.get("event") or "desconhecido")
    resumo = json.dumps(payload, ensure_ascii=False)[:1000]

    wh_log = OmieWebhookLog(
        evento=evento,
        payload_resumo=resumo,
        processado=False,
        recebido_em=agora_br(),
    )
    db.add(wh_log)
    db.commit()
    db.refresh(wh_log)

    if getattr(wh_log, "id", None):
        background_tasks.add_task(_processar_evento_omie_bg, wh_log.id, evento)

    return {"status": "ok", "evento": evento}
