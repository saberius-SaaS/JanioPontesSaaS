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
    _is_outgoing_message,
    _is_template_message
)

logger = logging.getLogger(__name__)
router = APIRouter()

SLA_CRITICO_SEGUNDOS = 300   # 5 minutos
SLA_ALERTA_SEGUNDOS = 180    # 3 minutos
BRT = timezone(timedelta(hours=-3))


def _obter_timestamps_periodo(periodo: str) -> tuple[int, int]:
    """
    Retorna (since, until) como timestamps Unix em segundos calculados estritamente
    no fuso horário de Brasília (UTC-3 / BRT).
    """
    now_br = datetime.now(BRT)
    p = (periodo or "hoje").lower().strip()
    if p == "hoje":
        # Início do dia de hoje (00:00:00 BRT) até o fim do dia de hoje (23:59:59 BRT)
        start_of_day = now_br.replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_day = now_br.replace(hour=23, minute=59, second=59, microsecond=999999)
        since_ts = int(start_of_day.timestamp())
        until_ts = int(end_of_day.timestamp())
    elif p == "7d":
        # 7 dias atrás a partir das 00:00:00 BRT
        start_7d = (now_br - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_day = now_br.replace(hour=23, minute=59, second=59, microsecond=999999)
        since_ts = int(start_7d.timestamp())
        until_ts = int(end_of_day.timestamp())
    elif p == "30d":
        # 30 dias atrás a partir das 00:00:00 BRT
        start_30d = (now_br - timedelta(days=30)).replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_day = now_br.replace(hour=23, minute=59, second=59, microsecond=999999)
        since_ts = int(start_30d.timestamp())
        until_ts = int(end_of_day.timestamp())
    elif p == "mes":
        # Início do mês atual (00:00:00 BRT)
        start_mes = now_br.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        end_of_day = now_br.replace(hour=23, minute=59, second=59, microsecond=999999)
        since_ts = int(start_mes.timestamp())
        until_ts = int(end_of_day.timestamp())
    else:
        since_ts = int((now_br - timedelta(days=1)).timestamp())
        until_ts = int(now_br.timestamp())
        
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


def _extrair_dados_summary(resp: Any) -> dict:
    """
    Extrai e normaliza com robustez os dados de relatório do Chatwoot, suportando
    dicionários diretos, payloads aninhados em 'data'/'payload' ou listas de métricas.
    """
    if not resp or not isinstance(resp, (dict, list)):
        return {}
    if isinstance(resp, list):
        res = {}
        for item in resp:
            if isinstance(item, dict):
                k = item.get("metric") or item.get("name") or item.get("key")
                v = item.get("value")
                if k is not None:
                    res[k] = v
        return res
    if isinstance(resp, dict):
        if "data" in resp and isinstance(resp["data"], dict):
            return _extrair_dados_summary(resp["data"])
        if "payload" in resp and isinstance(resp["payload"], dict):
            return _extrair_dados_summary(resp["payload"])
        if "payload" in resp and isinstance(resp["payload"], list):
            return _extrair_dados_summary(resp["payload"])
        return resp
    return {}


def _calcular_frt_conversa(conv: dict) -> Optional[float]:
    """
    Calcula o tempo de primeira resposta (FRT) em segundos para uma conversa.
    1. Verifica first_reply_created_at nativo do Chatwoot.
    2. Se ausente, analisa a lista de mensagens (tempo entre 1ª mensagem do cliente e 1ª resposta do atendente).
    """
    if not isinstance(conv, dict):
        return None
    
    first_reply = _parse_timestamp(conv.get("first_reply_created_at"))
    created_at = _parse_timestamp(conv.get("created_at"))
    if first_reply > 0 and created_at > 0 and first_reply >= created_at:
        return float(first_reply - created_at)
        
    messages = conv.get("messages") or []
    if isinstance(messages, list) and messages:
        t_in = None
        for m in messages:
            if isinstance(m, dict) and _is_incoming_message(m):
                t_in = _parse_timestamp(m.get("created_at"))
                break
        if t_in and t_in > 0:
            for m in messages:
                if isinstance(m, dict) and _is_outgoing_message(m):
                    t_out = _parse_timestamp(m.get("created_at"))
                    if t_out and t_out >= t_in:
                        return float(t_out - t_in)
                        
    return None


def _analisar_sla_conversa(conv: dict, area_key: str, acc_id: int) -> Optional[dict]:
    """
    Analisa se uma conversa aberta está aguardando retorno do atendente e calcula o tempo de espera real.
    Retorna objeto de alerta caso exceda o tempo de atenção (>= 3 min) ou crítico (>= 5 min).
    """
    if not isinstance(conv, dict):
        return None
    
    conv_id = conv.get("id")
    if not conv_id:
        return None

    # Status deve ser open / pendente
    st = str(conv.get("status") or "").lower()
    if st not in ("open", "pending", "unattended"):
        return None

    now_ts = int(time.time())
    
    # 1. Analisa histórico de mensagens para verificar quem falou por último
    messages = conv.get("messages") or []
    last_msg = conv.get("last_non_activity_message") or (messages[-1] if messages else None)
    
    # Se a última mensagem foi da empresa/atendente ou foi um Template Meta (ex: início de conversa aguardando cliente dar OK):
    if last_msg and isinstance(last_msg, dict):
        if _is_template_message(last_msg) or _is_outgoing_message(last_msg):
            return None
        content_str = str(last_msg.get("content") or "")
        if "[WhatsApp Enviado]" in content_str:
            return None

    # Se a conversa possui histórico de mensagens e nenhuma mensagem recebida do cliente (incoming)
    # (ex: conversa iniciada proativamente com envio de template onde o cliente ainda não visualizou/deu OK):
    if messages and isinstance(messages, list):
        has_incoming = any(_is_incoming_message(m) for m in messages if isinstance(m, dict))
        if not has_incoming:
            return None

    # Se não há mensagens no resumo e o contador de não lidas é 0, não há mensagem pendente do cliente
    if not messages and not last_msg and conv.get("unread_count", 0) == 0:
        return None

    # 2. Verifica tempo de espera com base na mensagem do cliente
    waiting_since = _parse_timestamp(conv.get("waiting_since"))
    ref_time = 0

    if last_msg and isinstance(last_msg, dict) and _is_incoming_message(last_msg):
        # Mensagem do cliente aguardando resposta do atendente
        ref_time = _parse_timestamp(last_msg.get("created_at")) or _parse_timestamp(conv.get("last_activity_at"))
    elif waiting_since > 0:
        ref_time = waiting_since
    elif conv.get("unread_count", 0) > 0:
        ref_time = _parse_timestamp(conv.get("last_activity_at")) or _parse_timestamp(conv.get("created_at"))
    else:
        return None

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
                "total_periodo": 0,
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
        # 1. Resumo oficial de métricas do Chatwoot no período exato
        summary_task = chatwoot_service.get_account_report_summary(acc_id, since_ts, until_ts)
        # 2. Lista de conversas abertas para cálculo em tempo real de SLA e contagem
        convs_open_task = chatwoot_service._request("GET", "conversations?status=open", account_id=acc_id)
        # 3. Lista de conversas resolvidas para contagem e métricas de resolução em tempo real
        convs_resolved_task = chatwoot_service._request("GET", "conversations?status=resolved", account_id=acc_id)
        
        summary_resp, convs_open_resp, convs_res_resp = await asyncio.gather(
            summary_task, convs_open_task, convs_resolved_task, return_exceptions=True
        )
        
        summary_raw = summary_resp if not isinstance(summary_resp, Exception) and summary_resp else {}
        summary_data = _extrair_dados_summary(summary_raw)
        
        convs_open_list = extract_conversations_payload(convs_open_resp) if not isinstance(convs_open_resp, Exception) else []
        convs_res_list = extract_conversations_payload(convs_res_resp) if not isinstance(convs_res_resp, Exception) else []
        
        # Extrair total de abertas a partir dos metadados da API ou do payload
        total_abertas_conta = len(convs_open_list)
        if isinstance(convs_open_resp, dict):
            meta = convs_open_resp.get("data", {}).get("meta") or convs_open_resp.get("meta") or {}
            if isinstance(meta, dict) and "count" in meta:
                try:
                    total_abertas_conta = int(meta["count"])
                except Exception:
                    total_abertas_conta = len(convs_open_list)

        # Contagem e análise de conversas resolvidas em tempo real
        real_resolvidas_conta = 0
        frt_amostras = []
        rt_amostras = []

        # Amostras de FRT em conversas abertas
        for conv in convs_open_list:
            frt = _calcular_frt_conversa(conv)
            if frt is not None and frt >= 0:
                frt_amostras.append(frt)

        # Resoluções e tempos em conversas resolvidas
        for conv in convs_res_list:
            if not isinstance(conv, dict):
                continue
            c_time = _parse_timestamp(conv.get("last_activity_at")) or _parse_timestamp(conv.get("created_at"))
            if c_time and c_time >= since_ts:
                real_resolvidas_conta += 1
            
            frt = _calcular_frt_conversa(conv)
            if frt is not None and frt >= 0:
                frt_amostras.append(frt)

            c_created = _parse_timestamp(conv.get("created_at"))
            c_resolved = _parse_timestamp(conv.get("last_activity_at"))
            if c_created > 0 and c_resolved >= c_created:
                rt_amostras.append(float(c_resolved - c_created))

        # Se summary_data vier zerado (ex: sem sync de Sidekiq no Chatwoot), usa as métricas reais
        summary_res_count = int(float(summary_data.get("resolutions_count") or 0))
        final_res_count = max(summary_res_count, real_resolvidas_conta)

        summary_frt = float(summary_data.get("avg_first_response_time") or 0)
        final_frt = summary_frt if summary_frt > 0 else (sum(frt_amostras) / len(frt_amostras) if frt_amostras else 0.0)

        summary_rt = float(summary_data.get("avg_resolution_time") or 0)
        final_rt = summary_rt if summary_rt > 0 else (sum(rt_amostras) / len(rt_amostras) if rt_amostras else 0.0)

        summary_conv_count = int(float(summary_data.get("conversations_count") or 0))
        final_conv_count = max(summary_conv_count, total_abertas_conta + final_res_count)
        
        return area_key, acc_id, summary_data, convs_open_list, total_abertas_conta, final_res_count, final_conv_count, final_frt, final_rt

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

    for area_key, acc_id, summary, open_convs, total_abertas_conta, res_count, conv_count, frt_val, rt_val in results:
        dept_nome = MAPA_NOMES_AREAS.get(area_key, area_key.capitalize())
        total_abertas += total_abertas_conta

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
            "abertas": total_abertas_conta,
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

    # Buscar agentes e conversas por conta permitida
    agents_map = {}

    async def _fetch_agents_and_convs(area_key: str, acc_id: int):
        dept_nome = MAPA_NOMES_AREAS.get(area_key, area_key.capitalize())
        agents_task = chatwoot_service.get_account_agents(acc_id)
        convs_task = chatwoot_service._request("GET", "conversations?status=all", account_id=acc_id)

        agents_list, convs_raw = await asyncio.gather(agents_task, convs_task, return_exceptions=True)

        # 1. Registrar todos os atendentes humanos da conta no mapa e coletar relatórios
        agent_reports = []
        if not isinstance(agents_list, Exception) and isinstance(agents_list, list):
            for ag in agents_list:
                if not isinstance(ag, dict):
                    continue
                ag_id = ag.get("id")
                ag_email = (ag.get("email") or "").lower().strip()
                if not ag_email or any(s in ag_email for s in ("tecnologia@", "bot@", "sistema@", "noreply@", "webhook@")):
                    continue
                ag_name = ag.get("name") or ag.get("available_name") or ag_email.split("@")[0].title()
                ag_avatar = ag.get("avatar_url") or ""

                if ag_email not in agents_map:
                    agents_map[ag_email] = {
                        "id": ag_id,
                        "email": ag_email,
                        "nome": ag_name,
                        "avatar": ag_avatar,
                        "departamentos": [dept_nome],
                        "conversas_atendidas": 0,
                        "conversas_resolvidas": 0,
                        "soma_frt": 0.0,
                        "count_frt": 0
                    }
                elif dept_nome not in agents_map[ag_email]["departamentos"]:
                    agents_map[ag_email]["departamentos"].append(dept_nome)

                if ag_id:
                    agent_reports.append((ag_email, chatwoot_service.get_agent_report_summary(acc_id, ag_id, since_ts, until_ts)))

        # Processar relatórios oficiais do Chatwoot se disponíveis
        for ag_email, rep_future in agent_reports:
            try:
                rep_raw = await rep_future
                rep_data = _extrair_dados_summary(rep_raw)
                if rep_data and ag_email in agents_map:
                    conv_count = int(float(rep_data.get("conversations_count") or 0))
                    res_count = int(float(rep_data.get("resolutions_count") or 0))
                    frt_val = float(rep_data.get("avg_first_response_time") or 0)
                    if conv_count > 0:
                        agents_map[ag_email]["conversas_atendidas"] += conv_count
                    if res_count > 0:
                        agents_map[ag_email]["conversas_resolvidas"] += res_count
                    if frt_val > 0:
                        agents_map[ag_email]["soma_frt"] += frt_val
                        agents_map[ag_email]["count_frt"] += 1
            except Exception as e:
                logger.debug(f"[METRICS AGENTS] Relatório summary indisponível para {ag_email}: {e}")

        # 2. Computar atendimentos, resoluções e tempos de resposta no período a partir das conversas
        convs_list = extract_conversations_payload(convs_raw) if not isinstance(convs_raw, Exception) else []
        if convs_list and isinstance(convs_list, list):
            for conv in convs_list:
                if not isinstance(conv, dict):
                    continue
                
                # Filtrar pelo período selecionado
                c_time = _parse_timestamp(conv.get("last_activity_at")) or _parse_timestamp(conv.get("created_at"))
                if c_time and c_time < since_ts:
                    continue

                assignee = conv.get("meta", {}).get("assignee") or {}
                ag_email = (assignee.get("email") or "").lower().strip()
                ag_name = assignee.get("name") or assignee.get("available_name") or (ag_email.split("@")[0].title() if ag_email else "")
                ag_avatar = assignee.get("avatar_url") or ""

                if not ag_email and ag_name:
                    for k_email, k_info in agents_map.items():
                        if k_info["nome"].lower() == ag_name.lower():
                            ag_email = k_email
                            break

                if not ag_email or any(s in ag_email for s in ("tecnologia@", "bot@", "sistema@", "noreply@", "webhook@")):
                    continue

                if ag_email not in agents_map:
                    agents_map[ag_email] = {
                        "email": ag_email,
                        "nome": ag_name or ag_email.split("@")[0].title(),
                        "avatar": ag_avatar,
                        "departamentos": [dept_nome],
                        "conversas_atendidas": 0,
                        "conversas_resolvidas": 0,
                        "soma_frt": 0.0,
                        "count_frt": 0
                    }
                elif dept_nome not in agents_map[ag_email]["departamentos"]:
                    agents_map[ag_email]["departamentos"].append(dept_nome)

                # Se o summary já preencheu os números do agente, não duplicar a contagem
                if agents_map[ag_email]["conversas_atendidas"] == 0:
                    agents_map[ag_email]["conversas_atendidas"] += 1
                    if conv.get("status") == "resolved":
                        agents_map[ag_email]["conversas_resolvidas"] += 1

                    frt = _calcular_frt_conversa(conv)
                    if frt is not None and frt >= 0:
                        agents_map[ag_email]["soma_frt"] += frt
                        agents_map[ag_email]["count_frt"] += 1
                else:
                    # Se não vier do summary (em produção), acumula cada conversa
                    agents_map[ag_email]["conversas_atendidas"] += 1
                    if conv.get("status") == "resolved":
                        agents_map[ag_email]["conversas_resolvidas"] += 1

                    frt = _calcular_frt_conversa(conv)
                    if frt is not None and frt >= 0:
                        agents_map[ag_email]["soma_frt"] += frt
                        agents_map[ag_email]["count_frt"] += 1

    tasks = [_fetch_agents_and_convs(area_key, acc_id) for area_key, acc_id in contas_permitidas.items()]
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
