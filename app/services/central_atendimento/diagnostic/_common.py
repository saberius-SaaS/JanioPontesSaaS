import logging
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime, timezone, timedelta

from app.core.config import settings
from app.core.chatwoot_service import (
    chatwoot_service,
    extract_phone_from_conversation,
    extract_phone_from_contact_info,
)
from app.services.central_atendimento.helpers import (
    MAPA_NOMES_AREAS,
    _parse_timestamp,
)

logger = logging.getLogger(__name__)


def _format_timestamp_br(val) -> str:
    """Converte Unix timestamp ou ISO-8601 para data/hora no fuso de Brasília (BRT, UTC-3)."""
    ts = _parse_timestamp(val)
    if not ts:
        return ""
    try:
        dt = datetime.fromtimestamp(ts, tz=timezone(timedelta(hours=-3)))
        return dt.strftime("%d/%m/%Y às %H:%M")
    except Exception:
        return ""


def _obter_area_e_inbox_por_account(account_id: int) -> Tuple[str, str, str]:
    """
    Retorna (area_key, area_nome, dept_inbox_phone) a partir do account_id.
    """
    area_key = "DIRETORIA"
    for k, v in settings.CHATWOOT_AREA_ACCOUNTS.items():
        if v == account_id:
            area_key = k
            break

    area_nome = MAPA_NOMES_AREAS.get(area_key, area_key.capitalize())
    dept_inbox_phone = settings.CHATWOOT_AREA_INBOX_PHONES.get(area_key, "+553433186219")
    return area_key, area_nome, dept_inbox_phone


def _format_msg(m: dict) -> dict:
    """Normaliza e formata dicionário de mensagem para exibição padronizada no diagnóstico."""
    sender_obj = m.get("sender") or {}
    sender_name = sender_obj.get("name") if isinstance(sender_obj, dict) else "Atendente"
    msg_type = m.get("message_type")
    is_client = (msg_type in (0, "incoming"))
    ts_fmt = _format_timestamp_br(m.get("created_at"))
    return {
        "id": m.get("id"),
        "message_type": msg_type,
        "is_client": is_client,
        "is_private": bool(m.get("private")),
        "sender": "Cliente" if is_client else sender_name,
        "content": m.get("content") or "",
        "created_at": m.get("created_at"),
        "created_at_fmt": ts_fmt
    }


async def extrair_dados_cliente(s_dict: dict, account_id: int) -> Tuple[Optional[str], str]:
    """
    Identifica de forma resiliente o telefone e o nome do cliente associado à conversa setorial.
    Consulta contatos caso os metadados diretos não contenham o número.
    """
    phone = extract_phone_from_conversation(s_dict)
    client_name = s_dict.get("meta", {}).get("sender", {}).get("name") or "Cliente WhatsApp"

    if not phone:
        sender_id = (
            s_dict.get("meta", {}).get("sender", {}).get("id") or
            s_dict.get("contact_inbox", {}).get("contact_id") or
            s_dict.get("contact", {}).get("id")
        )
        if sender_id:
            c_info = await chatwoot_service._request("GET", f"contacts/{sender_id}", account_id=account_id)
            if c_info:
                phone = extract_phone_from_contact_info(c_info)
                if isinstance(c_info, dict) and c_info.get("name"):
                    client_name = c_info.get("name")

    return phone, client_name
