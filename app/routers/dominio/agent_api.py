"""
Endpoints Zero Trust do Agente Local Domínio (/api/v1/dominio/*).
"""
import gzip
import io
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import verify_scheduler_key
from app.database import get_db
from app.models.dominio import DominioAgente
from app.schemas.dominio import (
    CommandAckRequest,
    CommandAckResponse,
    HeartbeatRequest,
    HeartbeatResponse,
    IngestRequest,
    IngestResponse,
)
from app.services.dominio import (
    confirmar_comando,
    get_dominio_hmac_secret,
    ingerir_lote,
    registrar_heartbeat,
    verificar_saude_dominio,
    verify_agent_hmac_request,
)

router = APIRouter(prefix="/api/v1/dominio", tags=["Dominio Agent API"])

MAX_DECOMPRESSED_BYTES = 10 * 1024 * 1024
MAX_COMPRESSED_BYTES = 2 * 1024 * 1024


async def _authenticate_agent_request(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[DominioAgente, bytes]:
    """Valida assinatura HMAC-SHA256 + anti-replay antes de carregar o agente com RLS."""
    agent_id_str = request.headers.get("X-Dominio-Agent-Id", "").strip()
    ts_str = request.headers.get("X-Dominio-Timestamp", "").strip()
    nonce = request.headers.get("X-Dominio-Nonce", "").strip()
    signature = request.headers.get("X-Dominio-Signature", "").strip()

    if not agent_id_str:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="X-Dominio-Agent-Id ausente.")

    try:
        agent_uuid = uuid.UUID(agent_id_str)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Agent ID inválido.")

    raw_body = await request.body()
    secret = get_dominio_hmac_secret()
    ok, reason = verify_agent_hmac_request(
        secret=secret,
        method=request.method,
        path=request.url.path,
        timestamp_str=ts_str,
        nonce=nonce,
        signature_hex=signature,
        body_bytes=raw_body,
        agent_id=agent_id_str,
    )
    if not ok:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=reason)

    is_pg = bool(getattr(getattr(db, "bind", None), "dialect", None) and db.bind.dialect.name == "postgresql")
    if is_pg:
        db.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))

    agente = db.execute(select(DominioAgente).where(DominioAgente.id == agent_uuid)).scalars().first()
    if not agente:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agente não cadastrado.")

    if is_pg:
        db.execute(
            text("SELECT set_config('app.current_tenant', :tid, true)"),
            {"tid": str(agente.tenant_id)},
        )
        db.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))

    if request.headers.get("Content-Encoding", "").lower() == "gzip":
        if len(raw_body) > MAX_COMPRESSED_BYTES:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Payload comprimido excede limite.")
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw_body)) as gz:
                body_bytes = gz.read(MAX_DECOMPRESSED_BYTES + 1)
        except Exception:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Payload gzip inválido.")
        if len(body_bytes) > MAX_DECOMPRESSED_BYTES:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Payload excede limite.")
    else:
        body_bytes = raw_body

    return agente, body_bytes


def _parse_json_model(body_bytes: bytes, model_cls):
    try:
        data = json.loads(body_bytes.decode("utf-8"))
        return model_cls.model_validate(data)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"JSON inválido: {exc}")


@router.post("/heartbeat", response_model=HeartbeatResponse)
async def agent_heartbeat(
    auth=Depends(_authenticate_agent_request),
    db: Session = Depends(get_db),
):
    agente, body_bytes = auth
    payload = _parse_json_model(body_bytes, HeartbeatRequest)
    agente, comandos = registrar_heartbeat(db, agente, payload)
    return HeartbeatResponse(
        status="OK",
        agente_id=agente.id,
        servidor_hora_utc=datetime.now(timezone.utc),
        comandos_pendentes=comandos,
    )


@router.post("/ingest", response_model=IngestResponse, status_code=status.HTTP_202_ACCEPTED)
async def agent_ingest(
    auth=Depends(_authenticate_agent_request),
    db: Session = Depends(get_db),
):
    agente, body_bytes = auth
    payload = _parse_json_model(body_bytes, IngestRequest)
    try:
        lote, replay = ingerir_lote(db, agente, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return IngestResponse(
        batch_uuid=lote.batch_uuid,
        accepted_count=lote.qtd_registros,
        idempotent_replay=replay,
        status=lote.status,
    )


@router.post("/commands/{comando_id}/ack", response_model=CommandAckResponse)
async def agent_command_ack(
    comando_id: uuid.UUID,
    auth=Depends(_authenticate_agent_request),
    db: Session = Depends(get_db),
):
    agente, body_bytes = auth
    payload = _parse_json_model(body_bytes, CommandAckRequest)
    cmd = confirmar_comando(db, agente, comando_id, payload)
    if not cmd:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comando não encontrado.")
    return CommandAckResponse(comando_id=cmd.id, status=cmd.status)


@router.post("/monitor/check-health")
async def monitor_check_health(
    db: Session = Depends(get_db),
    _auth: bool = Depends(verify_scheduler_key),
):
    """Job periódico (Cloud Scheduler) para detectar agente offline (>15m) e lotes PENDENTE (>30m)."""
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass
    return verificar_saude_dominio(db)
