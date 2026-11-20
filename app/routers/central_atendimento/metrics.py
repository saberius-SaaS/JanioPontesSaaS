from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from typing import Optional, Dict, Any, List
import logging

from app.database import get_db
from app.core.config import settings
from app.core.chatwoot_service import (
    chatwoot_service,
    extract_phone_from_conversation,
    extract_conversations_payload
)
from .helpers import (
    _obter_usuario_atual,
    _obter_contas_permitidas_usuario,
    MAPA_NOMES_AREAS,
    _parse_timestamp,
    _is_incoming_message,
    _is_outgoing_message,
    _is_template_message
)
from app.services.central_atendimento.metrics import (
    SLA_CRITICO_SEGUNDOS,
    SLA_ALERTA_SEGUNDOS,
    BRT,
    _obter_timestamps_periodo,
    _formatar_tempo_segundos,
    _extrair_dados_summary,
    _calcular_frt_conversa,
    _analisar_sla_conversa,
    calcular_resumo_operacional,
    calcular_metricas_atendentes
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/metricas/resumo")
async def obter_resumo_metricas(
    request: Request,
    periodo: Optional[str] = Query("hoje", description="hoje, 7d, 30d, mes"),
    db: Session = Depends(get_db)
):
    """
    Retorna resumo das métricas operacionais e alertas de SLA para as contas permitidas ao usuário.
    """
    user = _obter_usuario_atual(request, db)
    contas_permitidas = _obter_contas_permitidas_usuario(user, db)
    user_is_admin = (user.nivel in ("ADMIN", "MASTER")) if user else False
    db.close()

    return await calcular_resumo_operacional(
        contas_permitidas=contas_permitidas,
        periodo=periodo,
        user_is_admin=user_is_admin,
        chatwoot_svc=chatwoot_service
    )


@router.get("/metricas/atendentes")
async def obter_metricas_atendentes(
    request: Request,
    periodo: Optional[str] = Query("hoje", description="hoje, 7d, 30d, mes"),
    db: Session = Depends(get_db)
):
    """
    Retorna métricas de produtividade individual e coletiva dos atendentes nas contas permitidas.
    """
    user = _obter_usuario_atual(request, db)
    contas_permitidas = _obter_contas_permitidas_usuario(user, db)
    user_is_admin = (user.nivel in ("ADMIN", "MASTER")) if user else False
    db.close()

    return await calcular_metricas_atendentes(
        contas_permitidas=contas_permitidas,
        periodo=periodo,
        user_is_admin=user_is_admin,
        chatwoot_svc=chatwoot_service
    )


__all__ = [
    "router",
    "obter_resumo_metricas",
    "obter_metricas_atendentes",
    "SLA_CRITICO_SEGUNDOS",
    "SLA_ALERTA_SEGUNDOS",
    "BRT",
    "chatwoot_service",
    "extract_phone_from_conversation",
    "extract_conversations_payload",
    "_obter_usuario_atual",
    "_obter_contas_permitidas_usuario",
    "MAPA_NOMES_AREAS",
    "_parse_timestamp",
    "_is_incoming_message",
    "_is_outgoing_message",
    "_is_template_message",
    "_obter_timestamps_periodo",
    "_formatar_tempo_segundos",
    "_extrair_dados_summary",
    "_calcular_frt_conversa",
    "_analisar_sla_conversa",
    "calcular_resumo_operacional",
    "calcular_metricas_atendentes"
]
