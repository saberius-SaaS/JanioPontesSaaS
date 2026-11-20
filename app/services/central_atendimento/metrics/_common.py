from typing import Optional, Any
import time
import logging
from datetime import datetime, timezone, timedelta

from app.core.chatwoot_service import (
    chatwoot_service as default_chatwoot_service,
    extract_phone_from_conversation,
    extract_conversations_payload
)
from app.services.central_atendimento.helpers import (
    MAPA_NOMES_AREAS,
    _parse_timestamp,
    _is_incoming_message,
    _is_outgoing_message,
    _is_template_message
)

logger = logging.getLogger(__name__)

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
        start_of_day = now_br.replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_day = now_br.replace(hour=23, minute=59, second=59, microsecond=999999)
        since_ts = int(start_of_day.timestamp())
        until_ts = int(end_of_day.timestamp())
    elif p == "7d":
        start_7d = (now_br - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_day = now_br.replace(hour=23, minute=59, second=59, microsecond=999999)
        since_ts = int(start_7d.timestamp())
        until_ts = int(end_of_day.timestamp())
    elif p == "30d":
        start_30d = (now_br - timedelta(days=30)).replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_day = now_br.replace(hour=23, minute=59, second=59, microsecond=999999)
        since_ts = int(start_30d.timestamp())
        until_ts = int(end_of_day.timestamp())
    elif p == "mes":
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
    
    # Se a última mensagem foi da empresa/atendente ou foi um Template Meta:
    if last_msg and isinstance(last_msg, dict):
        if _is_template_message(last_msg) or _is_outgoing_message(last_msg):
            return None
        content_str = str(last_msg.get("content") or "")
        if "[WhatsApp Enviado]" in content_str:
            return None

    # Se a conversa possui mensagens e nenhuma foi do cliente:
    if messages and isinstance(messages, list):
        has_incoming = any(_is_incoming_message(m) for m in messages if isinstance(m, dict))
        if not has_incoming:
            return None

    # Se não há mensagens e contador de não lidas é 0:
    if not messages and not last_msg and conv.get("unread_count", 0) == 0:
        return None

    # 2. Verifica tempo de espera com base na mensagem do cliente
    waiting_since = _parse_timestamp(conv.get("waiting_since"))
    ref_time = 0

    if last_msg and isinstance(last_msg, dict) and _is_incoming_message(last_msg):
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
