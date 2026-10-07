from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from typing import Optional, Dict, Any, List
import asyncio
import time
import logging
from datetime import datetime, timezone, timedelta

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
    _is_outgoing_message
)

logger = logging.getLogger(__name__)
router = APIRouter()

SLA_CRITICO_SEGUNDOS = 300   # 5 minutos
SLA_ALERTA_SEGUNDOS = 180    # 3 minutos


def _obter_timestamps_periodo(periodo: str) -> tuple[int, int]:
    """Retorna (since, until) como timestamps Unix em segundos para o período solicitado."""
    now_dt = datetime.now(timezone.utc)
    until_ts = int(now_dt.timestamp())
    
    p = (periodo or "hoje").lower().strip()
    if p == "hoje":
        # Início do dia de hoje (00:00:00 UTC-3 / Brasília)
        start_of_day = now_dt.replace(hour=3, minute=0, second=0, microsecond=0) # UTC approx 00:00 BRT
        if start_of_day > now_dt:
            start_of_day -= timedelta(days=1)
        since_ts = int(start_of_day.timestamp())
    elif p == "7d":
        since_ts = int((now_dt - timedelta(days=7)).timestamp())
    elif p == "30d":
        since_ts = int((now_dt - timedelta(days=30)).timestamp())
    elif p == "mes":
        # Início do mês atual
        start_of_month = now_dt.replace(day=1, hour=3, minute=0, second=0, microsecond=0)
        since_ts = int(start_of_month.timestamp())
    else:
        since_ts = int((now_dt - timedelta(days=1)).timestamp())
        
    return since_ts, until_ts


def _formatar_tempo_segundos(segundos: int) -> str:
    """Formata segundos em texto legível (ex: '2 min', '45 min', '1h 15m')."""
    if segundos <= 0:
        return "0s"
    if segundos < 60:
        return f"{segundos}s"
    minutos = segundos // 60
    if minutos < 60:
        return f"{minutos} min"
    horas = minutos // 60
    resto_min = minutos % 60
    if resto_min == 0:
        return f"{horas}h"
    return f"{horas}h {resto_min}m"


def _analisar_sla_conversa(conv: dict, area_key: str, acc_id: int) -> Optional[dict]:
    """
    Analisa se uma conversa aberta está aguardando retorno e calcula o tempo de espera.
    Retorna objeto de alerta caso exceda o tempo de atenção.
    """
    if not isinstance(conv, dict):
        return None
    
    conv_id = conv.get("id")
    if not conv_id:
        return None

    now_ts = int(time.time())
    
    # Verifica última atividade ou waiting_since
    waiting_since = _parse_timestamp(conv.get("waiting_since"))
    last_activity = _parse_timestamp(conv.get("last_activity_at")) or _parse_timestamp(conv.get("created_at"))
    
    # Se waiting_since não for fornecido diretamente pelo Chatwoot, calcula com base na última mensagem
    messages = conv.get("messages") or []
    last_msg = conv.get("last_non_activity_message") or (messages[-1] if messages else None)
    
    # Verifica se a última mensagem foi do cliente (incoming)
    ultima_foi_cliente = False
    if last_msg:
        ultima_foi_cliente = _is_incoming_message(last_msg)
    else:
        # Se não tem mensagens ou não identificou, assume incoming se não houver atendente ou status bot
        ultima_foi_cliente = True

    if not ultima_foi_cliente and waiting_since == 0:
        # Atendente já respondeu por último e cliente ainda não replicou
        return None

    ref_time = waiting_since if waiting_since > 0 else last_activity
    if ref_time <= 0:
        ref_time = now_ts

    tempo_espera_seg = max(0, now_ts - ref_time)
    
    # Só alerta se ultrapassar o limiar de atenção (180s = 3 min)
    if tempo_espera_seg < SLA_ALERTA_SEGUNDOS:
        return None

    gravidade = "critico" if tempo_espera_seg >= SLA_CRITICO_SEGUNDOS else "alerta"
    
    # Extrai dados do cliente e atendente
    meta = conv.get("meta") or {}
    sender = meta.get("sender") or conv.get("contact") or {}
    cliente_nome = sender.get("name") or "Cliente"
    cliente_phone = extract_phone_from_conversation(conv) or ""
    
    assignee = meta.get("assignee") or {}
    atendente_nome = assignee.get("name") or "Não Atribuído"

    return {
        "conversa_id": conv_id,
        "account_id": acc_id,
        "departamento": MAPA_NOMES_AREAS.get(area_key, area_key.capitalize()),
        "area_key": area_key,
        "cliente_nome": cliente_nome,
        "cliente_telefone": cliente_phone,
        "atendente_nome": atendente_nome,
        "tempo_espera_segundos": tempo_espera_seg,
        "tempo_espera_formatado": _formatar_tempo_segundos(tempo_espera_seg),
        "gravidade": gravidade,
        "status": conv.get("status", "open")
    }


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

    if not contas_permitidas:
        return {
            "status": "success",
            "is_admin": user_is_admin,
            "periodo": periodo,
            "kpis": {
                "total_abertas": 0,
                "total_resolvidas": 0,
                "sla_estourado_5min": 0,
                "sla_em_alerta_3min": 0,
                "tempo_medio_primeira_resposta": "0s",
                "tempo_medio_resolucao": "0s"
            },
            "alertas_sla": [],
            "departamentos": []
        }

    since_ts, until_ts = _obter_timestamps_periodo(periodo)

    # Tarefas assíncronas para buscar dados em paralelo
    async def _fetch_account_data(area_key: str, acc_id: int):
        # 1. Resumo oficial de métricas do Chatwoot
        summary_task = chatwoot_service.get_account_report_summary(acc_id, since_ts, until_ts)
        # 2. Lista de conversas abertas para cálculo em tempo real de SLA
        convs_open_task = chatwoot_service._request("GET", "conversations?status=open", account_id=acc_id)
        
        summary_resp, convs_resp = await asyncio.gather(summary_task, convs_open_task, return_exceptions=True)
        
        summary_data = summary_resp if isinstance(summary_resp, dict) else {}
        convs_list = extract_conversations_payload(convs_resp) if not isinstance(convs_resp, Exception) else []
        
        return area_key, acc_id, summary_data, convs_list

    tasks = [_fetch_account_data(area_key, acc_id) for area_key, acc_id in contas_permitidas.items()]
    results = await asyncio.gather(*tasks)

    total_abertas = 0
    total_resolvidas = 0
    total_conversas_periodo = 0
    soma_frt_seg = 0
    count_frt = 0
    soma_rt_seg = 0
    count_rt = 0

    alertas_sla = []
    dept_metrics = []

    for area_key, acc_id, summary, open_convs in results:
        dept_nome = MAPA_NOMES_AREAS.get(area_key, area_key.capitalize())
        abertas_dept = len(open_convs)
        total_abertas += abertas_dept

        # Analisar SLAs de conversas abertas
        alertas_dept_criticos = 0
        alertas_dept_warning = 0
        for conv in open_convs:
            alerta = _analisar_sla_conversa(conv, area_key, acc_id)
            if alerta:
                alertas_sla.append(alerta)
                if alerta["gravidade"] == "critico":
                    alertas_dept_criticos += 1
                else:
                    alertas_dept_warning += 1

        # Dados do summary oficial
        res_count = int(summary.get("resolutions_count") or 0)
        conv_count = int(summary.get("conversations_count") or 0)
        frt_val = float(summary.get("avg_first_response_time") or 0)
        rt_val = float(summary.get("avg_resolution_time") or 0)

        total_resolvidas += res_count
        total_conversas_periodo += conv_count

        if frt_val > 0:
            soma_frt_seg += frt_val
            count_frt += 1
        if rt_val > 0:
            soma_rt_seg += rt_val
            count_rt += 1

        dept_metrics.append({
            "area_key": area_key,
            "departamento": dept_nome,
            "account_id": acc_id,
            "abertas": abertas_dept,
            "resolvidas": res_count,
            "total_periodo": conv_count,
            "sla_estourado": alertas_dept_criticos,
            "sla_alerta": alertas_dept_warning,
            "tempo_medio_resposta": _formatar_tempo_segundos(int(frt_val)),
            "tempo_medio_resolucao": _formatar_tempo_segundos(int(rt_val))
        })

    # Ordenar alertas de SLA por maior tempo de espera primeiro
    alertas_sla.sort(key=lambda x: x["tempo_espera_segundos"], reverse=True)

    avg_frt = int(soma_frt_seg / count_frt) if count_frt > 0 else 0
    avg_rt = int(soma_rt_seg / count_rt) if count_rt > 0 else 0

    criticos_count = sum(1 for a in alertas_sla if a["gravidade"] == "critico")
    alertas_count = sum(1 for a in alertas_sla if a["gravidade"] == "alerta")

    return {
        "status": "success",
        "is_admin": user_is_admin,
        "periodo": periodo,
        "kpis": {
            "total_abertas": total_abertas,
            "total_resolvidas": total_resolvidas,
            "total_periodo": total_conversas_periodo,
            "sla_estourado_5min": criticos_count,
            "sla_em_alerta_3min": alertas_count,
            "tempo_medio_primeira_resposta": _formatar_tempo_segundos(avg_frt),
            "tempo_medio_resolucao": _formatar_tempo_segundos(avg_rt)
        },
        "alertas_sla": alertas_sla,
        "departamentos": dept_metrics
    }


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

    if not contas_permitidas:
        return {"status": "success", "atendentes": []}

    since_ts, until_ts = _obter_timestamps_periodo(periodo)

    # 1. Buscar agentes e relatórios por conta
    agents_map = {} # email -> {nome, email, avatar, departamentos, conversas, resolvidas, tempo_medio}

    async def _fetch_agents_account(area_key: str, acc_id: int):
        agents_list = await chatwoot_service.get_account_agents(acc_id)
        dept_nome = MAPA_NOMES_AREAS.get(area_key, area_key.capitalize())
        
        agent_reports = []
        for ag in agents_list:
            if not isinstance(ag, dict):
                continue
            ag_id = ag.get("id")
            ag_email = (ag.get("email") or "").lower().strip()
            # Ignora bot ou usuário de sistema automático se necessário
            if "tecnologia@" in ag_email or "bot@" in ag_email:
                continue
            if ag_id:
                agent_reports.append((ag, acc_id, dept_nome, chatwoot_service.get_agent_report_summary(acc_id, ag_id, since_ts, until_ts)))

        for ag, a_id, d_name, report_future in agent_reports:
            rep = await report_future
            rep_data = rep if isinstance(rep, dict) else {}
            
            ag_email = (ag.get("email") or "").lower().strip()
            ag_name = ag.get("name") or ag_email.split("@")[0]
            ag_avatar = ag.get("avatar_url") or ""

            conv_count = int(rep_data.get("conversations_count") or 0)
            res_count = int(rep_data.get("resolutions_count") or 0)
            frt_val = float(rep_data.get("avg_first_response_time") or 0)

            if ag_email not in agents_map:
                agents_map[ag_email] = {
                    "email": ag_email,
                    "nome": ag_name,
                    "avatar": ag_avatar,
                    "departamentos": [d_name],
                    "conversas_atendidas": conv_count,
                    "conversas_resolvidas": res_count,
                    "soma_frt": frt_val,
                    "count_frt": 1 if frt_val > 0 else 0
                }
            else:
                if d_name not in agents_map[ag_email]["departamentos"]:
                    agents_map[ag_email]["departamentos"].append(d_name)
                agents_map[ag_email]["conversas_atendidas"] += conv_count
                agents_map[ag_email]["conversas_resolvidas"] += res_count
                if frt_val > 0:
                    agents_map[ag_email]["soma_frt"] += frt_val
                    agents_map[ag_email]["count_frt"] += 1

    tasks = [_fetch_agents_account(area_key, acc_id) for area_key, acc_id in contas_permitidas.items()]
    await asyncio.gather(*tasks)

    # Formatar lista final
    lista_atendentes = []
    for ag in agents_map.values():
        avg_frt = int(ag["soma_frt"] / ag["count_frt"]) if ag["count_frt"] > 0 else 0
        lista_atendentes.append({
            "nome": ag["nome"],
            "email": ag["email"],
            "avatar": ag["avatar"],
            "departamentos": ", ".join(ag["departamentos"]),
            "conversas_atendidas": ag["conversas_atendidas"],
            "conversas_resolvidas": ag["conversas_resolvidas"],
            "tempo_medio_resposta": _formatar_tempo_segundos(avg_frt)
        })

    # Ordenar por maior volume de conversas atendidas
    lista_atendentes.sort(key=lambda x: x["conversas_atendidas"], reverse=True)

    return {
        "status": "success",
        "is_admin": user_is_admin,
        "periodo": periodo,
        "atendentes": lista_atendentes
    }
