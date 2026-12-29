"""
Rotas agendadas (Cloud Scheduler) para operação contínua do Hub Domínio (Marco 4).
Protegidas por X-Scheduler-Key (verify_scheduler_key).
"""
import logging
from datetime import timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import verify_scheduler_key
from app.core.timezone import agora_br, hoje_br
from app.database import get_db
from app.models.dominio import DominioAgente, DominioComando
from app.services.dominio.monitoring_service import verificar_saude_dominio
from app.services.dominio.ingestion_service import enfileirar_comando

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Dominio Scheduler"])


def _comando_pendente_existe(
    db: Session,
    agente_id,
    comando: str,
    competencia: str | None = None,
    apenas_global: bool = True,
) -> bool:
    ativos = (
        db.execute(
            select(DominioComando).where(
                DominioComando.agente_id == agente_id,
                DominioComando.comando == comando,
                DominioComando.status.in_(("PENDENTE", "ENTREGUE")),
            )
        )
        .scalars()
        .all()
    )
    for c in ativos:
        params = c.parametros_json or {}
        if apenas_global and (params.get("codi_emp") or params.get("codi_emps")):
            continue
        if competencia is None or params.get("competencia") == competencia:
            return True
    return False


@router.post("/scheduler/dominio/health-check")
async def scheduler_dominio_health_check(
    db: Session = Depends(get_db),
    _auth: bool = Depends(verify_scheduler_key),
):
    """Verifica agentes sem heartbeat (> 3 min no expediente) e lotes presos (> 30 min)."""
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    resultado = verificar_saude_dominio(db)
    if resultado.get("status_geral") == "ALERTA":
        logger.warning("[DOMINIO HEALTH CHECK] Alerta: %s", resultado.get("alertas"))
    return resultado


@router.post("/scheduler/dominio/sync-noturno")
async def scheduler_dominio_sync_noturno(
    db: Session = Depends(get_db),
    _auth: bool = Depends(verify_scheduler_key),
):
    """
    Dispara ciclo noturno (02:00 BRT) para agentes ativos:
    SYNC_CADASTRO, SYNC_COMPETENCIA e RECONCILIAR_HASH (Q08).
    """
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    hoje = hoje_br()
    comp_atual = hoje.strftime("%m/%Y")
    mes_anterior = (hoje.replace(day=1) - timedelta(days=1)).strftime("%m/%Y")
    competencias = [comp_atual, mes_anterior]

    agentes = (
        db.execute(select(DominioAgente).where(DominioAgente.status != "INATIVO"))
        .scalars()
        .all()
    )

    enfileirados = 0
    for ag in agentes:
        if not _comando_pendente_existe(db, ag.id, "SYNC_CADASTRO"):
            enfileirar_comando(
                db,
                tenant_id=ag.tenant_id,
                agente_id=ag.id,
                comando="SYNC_CADASTRO",
                parametros={"origem": "SCHEDULER_NOTURNO"},
                solicitado_por="cloud-scheduler",
            )
            enfileirados += 1

        for comp in competencias:
            if not _comando_pendente_existe(db, ag.id, "SYNC_COMPETENCIA", comp):
                enfileirar_comando(
                    db,
                    tenant_id=ag.tenant_id,
                    agente_id=ag.id,
                    comando="SYNC_COMPETENCIA",
                    parametros={"competencia": comp, "origem": "SCHEDULER_NOTURNO"},
                    solicitado_por="cloud-scheduler",
                )
                enfileirados += 1

            if not _comando_pendente_existe(db, ag.id, "RECONCILIAR_PARTICAO", comp):
                enfileirar_comando(
                    db,
                    tenant_id=ag.tenant_id,
                    agente_id=ag.id,
                    comando="RECONCILIAR_PARTICAO",
                    parametros={"competencia": comp, "origem": "SCHEDULER_NOTURNO"},
                    solicitado_por="cloud-scheduler",
                )
                enfileirados += 1

    return {
        "executado_em": agora_br().isoformat(),
        "agentes_avaliados": len(agentes),
        "comandos_enfileirados": enfileirados,
        "competencias": competencias,
    }
