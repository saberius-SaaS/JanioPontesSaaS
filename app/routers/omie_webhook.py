"""Webhook receiver para eventos em tempo real da Omie."""
from __future__ import annotations

import json
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.timezone import agora_br
from app.database import get_db
from app.models.financeiro import OmieWebhookLog

router = APIRouter(prefix="/api/webhooks", tags=["Webhooks Omie"])


@router.post("/omie", status_code=status.HTTP_200_OK)
async def receber_webhook_omie(
    request: Request,
    db: Session = Depends(get_db),
    x_omie_token: Optional[str] = Header(default=None, alias="X-Omie-Token"),
):
    """Recebe notificações de eventos da Omie (Contas a Receber, Contratos, NFS-e)."""
    expected_token = settings.OMIE_WEBHOOK_TOKEN
    if expected_token and x_omie_token != expected_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de webhook Omie inválido.",
        )

    try:
        payload: Dict[str, Any] = await request.json()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payload JSON inválido.",
        )

    evento = str(payload.get("topic") or payload.get("event") or "desconhecido")
    resumo = json.dumps(payload, ensure_ascii=False)[:1000]

    log = OmieWebhookLog(
        evento=evento,
        payload_resumo=resumo,
        processado=True,
        recebido_em=agora_br(),
    )
    db.add(log)
    db.commit()

    return {"status": "ok", "evento": evento}
