"""
Monitoramento de saúde do Agente Domínio e alerta de lotes pendentes (> 30 min).
"""
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import agora_br, para_brasilia
from app.models.dominio import DominioAgente, DominioSyncLote


def _esta_em_expediente(dt_br: datetime) -> bool:
    """Expediente oficial: Segunda a Sexta, 08:00 às 17:00 BRT."""
    if dt_br.weekday() >= 5:
        return False
    return 8 <= dt_br.hour < 17


def verificar_saude_dominio(
    db: Session,
    *,
    tenant_id: Optional[uuid.UUID] = None,
    max_heartbeat_min: int = 15,
    max_lote_pendente_min: int = 30,
    now_br: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Detecta agentes sem heartbeat (> 15 min no expediente) e lotes PENDENTE (> 30 min).
    """
    agora = now_br or agora_br()
    em_expediente = _esta_em_expediente(agora)
    limite_hb = agora - timedelta(minutes=max_heartbeat_min)
    limite_lote = agora - timedelta(minutes=max_lote_pendente_min)

    stmt_ag = select(DominioAgente)
    stmt_lotes = select(DominioSyncLote).where(DominioSyncLote.status == "PENDENTE")
    if tenant_id is not None:
        stmt_ag = stmt_ag.where(DominioAgente.tenant_id == tenant_id)
        stmt_lotes = stmt_lotes.where(DominioSyncLote.tenant_id == tenant_id)

    agentes = db.execute(stmt_ag).scalars().all()
    lotes_pendentes = db.execute(stmt_lotes).scalars().all()

    agentes_offline: List[Dict[str, Any]] = []
    for ag in agentes:
        if ag.status == "INATIVO":
            continue
        hb = para_brasilia(ag.ultimo_heartbeat_em) if ag.ultimo_heartbeat_em else None
        if hb is None or hb < limite_hb:
            if ag.status != "OFFLINE":
                ag.status = "OFFLINE"
            if em_expediente:
                agentes_offline.append(
                    {
                        "agente_id": str(ag.id),
                        "nome": ag.nome,
                        "ultimo_heartbeat_em": hb.isoformat() if hb else None,
                    }
                )

    lotes_atrasados: List[Dict[str, Any]] = []
    for lote in lotes_pendentes:
        if (lote.qtd_registros or 0) == 0:
            lote.status = "PROCESSADO"
            lote.processado_em = lote.processado_em or agora
            continue
        criado = para_brasilia(lote.criado_em) if lote.criado_em else None
        if criado and criado < limite_lote:
            minutos = int((agora - criado).total_seconds() // 60)
            lotes_atrasados.append(
                {
                    "lote_id": str(lote.id),
                    "batch_uuid": str(lote.batch_uuid),
                    "query_id": lote.query_id,
                    "minutos_pendente": minutos,
                }
            )

    db.commit()

    alertas: List[str] = []
    if agentes_offline:
        alertas.append(f"{len(agentes_offline)} agente(s) sem heartbeat há > {max_heartbeat_min} min no expediente.")
    if lotes_atrasados:
        alertas.append(f"{len(lotes_atrasados)} lote(s) em status PENDENTE há > {max_lote_pendente_min} min.")

    return {
        "em_expediente": em_expediente,
        "agentes_offline": agentes_offline,
        "lotes_atrasados": lotes_atrasados,
        "alertas": alertas,
        "status_geral": "ALERTA" if alertas else "SAUDAVEL",
    }
