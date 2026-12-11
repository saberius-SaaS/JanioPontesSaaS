import asyncio
import logging
import re
import time
from typing import Optional, Any
from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.core.chatwoot_service import chatwoot_service
from app.services.central_atendimento.helpers import (
    _obter_contas_permitidas_usuario,
    MAPA_NOMES_AREAS,
    _calcular_can_reply_conversa,
    _is_incoming_message,
    _is_outgoing_message,
    _is_template_message,
    remover_cabecalho_atendente
)
from ._common import (
    _CONVERSAS_CACHE,
    _CACHE_TTL,
    _LAST_KNOWN_ACCOUNT_CONVS,
    obter_mapa_telefones_saas,
    resolver_info_por_telefone
)

logger = logging.getLogger(__name__)


async def listar_conversas_operacionais(
    db: Session,
    user: Any,
    area: Optional[str] = "ALL",
    status_filter: Optional[str] = "open",
    query: Optional[str] = None
) -> dict:
    """
    Lista conversas filtradas respeitando as permissões do departamento do usuário.
    Garante estabilidade visual com fallback e deduplicação estrita de atendimentos ativos.
    """
    def _carregar_contexto_db_e_fechar():
        contas = _obter_contas_permitidas_usuario(user, db)
        u_name = user.nome if user else "Atendente"
        u_admin = (user.nivel in ("ADMIN", "MASTER")) if user else False
        u_id = str(user.id) if user else "anon"
        t_id = user.tenant_id if user else None
        m_telefones = obter_mapa_telefones_saas(db, tenant_id=t_id)
        if hasattr(db, "close"):
            db.close()
        return contas, u_name, u_admin, u_id, m_telefones

    contas_permitidas, user_name, user_is_admin, user_id_str, mapa_telefones = await asyncio.to_thread(
        _carregar_contexto_db_e_fechar
    )

    if not contas_permitidas:
        return {
            "status": "success",
            "user_name": user_name,
            "conversations": [],
            "areas_permitidas": [],
            "counts_per_area": {"ALL": 0},
            "unassigned_count": 0,
            "is_admin": user_is_admin
        }

    area_norm = (area or "ALL").upper().strip()
    st_norm = status_filter or "open"
    q_norm = (query or "").strip().lower()
    cache_key = f"{user_id_str}:{area_norm}:{st_norm}:{q_norm}"

    now = time.time()
    if cache_key in _CONVERSAS_CACHE:
        cached_time, cached_data = _CONVERSAS_CACHE[cache_key]
        if now - cached_time < _CACHE_TTL:
            return cached_data

    if area_norm != "ALL" and area_norm not in contas_permitidas:
        raise HTTPException(status_code=403, detail=f"Acesso negado: Você não possui permissão para acessar a pasta/área '{area_norm}'.")

    all_conversations = []
    st_param = "open" if st_norm == "open" else st_norm
    counts_per_area = {k: 0 for k in contas_permitidas.keys()}
    counts_per_area["ALL"] = 0

    sem = asyncio.Semaphore(5)

    async def _fetch_account_convs(area_key: str, acc_id: int):
        async with sem:
            try:
                resp = await chatwoot_service._request("GET", f"conversations?status={st_param}", account_id=acc_id)
                if resp is None and acc_id in _LAST_KNOWN_ACCOUNT_CONVS:
                    return area_key, _LAST_KNOWN_ACCOUNT_CONVS[acc_id]

                if isinstance(resp, dict):
                    if "data" in resp and isinstance(resp["data"], dict):
                        payload_convs = resp["data"].get("payload") or []
                    else:
                        payload_convs = resp.get("payload") or []
                elif isinstance(resp, list):
                    payload_convs = resp
                else:
                    payload_convs = []

                convs = []
                seen_ids = set()

                for conv in payload_convs:
                    if not isinstance(conv, dict):
                        continue
                    conv_id = conv.get("id")
                    if not conv_id or conv_id in seen_ids:
                        continue
                    seen_ids.add(conv_id)

                    c_status = conv.get("status")
                    if st_norm == "open" and c_status not in ("open", "pending"):
                        continue
                    elif st_norm != "all" and st_norm != "open" and c_status != st_norm:
                        continue

                    meta = conv.get("meta", {})
                    sender = meta.get("sender", {})
                    raw_sender_name = (sender.get("name") or "").strip()
                    sender_phone = sender.get("phone_number") or ""

                    info = resolver_info_por_telefone(sender_phone, mapa_telefones)
                    if info:
                        sender_name = info.get("display") or ""
                        contact_name = info.get("name") or sender_name
                        company_name = info.get("company") or ""
                    elif raw_sender_name and raw_sender_name not in ("Cliente WhatsApp", "Contato Chatwoot") and not raw_sender_name.startswith("+"):
                        sender_name = raw_sender_name
                        m = re.match(r"^(.*?)\s*\((.*?)\)$", raw_sender_name)
                        if m:
                            contact_name = m.group(1).strip()
                            company_name = m.group(2).strip()
                        else:
                            contact_name = raw_sender_name
                            company_name = ""
                    else:
                        sender_name = raw_sender_name or "Cliente WhatsApp"
                        contact_name = sender_name
                        company_name = ""

                    if q_norm:
                        n = sender_name.lower()
                        p = sender_phone.lower()
                        c_name = contact_name.lower()
                        comp = company_name.lower()
                        if q_norm not in n and q_norm not in p and q_norm not in c_name and q_norm not in comp:
                            continue

                    last_msg_content = ""
                    last_msg_time = conv.get("last_activity_at") or conv.get("timestamp") or 0
                    messages = conv.get("messages", [])
                    last_m = messages[-1] if messages else (conv.get("last_non_activity_message") or {})
                    if last_m:
                        last_msg_content = remover_cabecalho_atendente(last_m.get("content") or "")

                    can_reply_val = _calcular_can_reply_conversa(conv_dict=conv)

                    is_template_msg = (_is_template_message(last_m) if last_m and isinstance(last_m, dict) else False) or ("[WhatsApp Enviado]" in last_msg_content)
                    has_incoming = any(_is_incoming_message(m) for m in messages if isinstance(m, dict)) if messages else False

                    is_waiting_customer = False
                    if is_template_msg or (messages and not has_incoming):
                        is_waiting_customer = True
                    elif last_m and isinstance(last_m, dict) and _is_outgoing_message(last_m) and conv.get("unread_count", 0) == 0:
                        is_waiting_customer = True

                    is_template_waiting = is_template_msg or (bool(messages) and not has_incoming)

                    convs.append({
                        "id": conv.get("id"),
                        "uuid": conv.get("uuid"),
                        "account_id": acc_id,
                        "inbox_id": conv.get("inbox_id"),
                        "area_key": area_key,
                        "area_nome": MAPA_NOMES_AREAS.get(area_key, area_key.capitalize()),
                        "status": c_status,
                        "unread_count": conv.get("unread_count", 0),
                        "can_reply": can_reply_val,
                        "is_waiting_customer": is_waiting_customer,
                        "is_template_waiting": is_template_waiting,
                        "created_at": conv.get("created_at"),
                        "last_activity_at": last_msg_time,
                        "client_name": sender_name,
                        "contact_name": contact_name,
                        "company_name": company_name,
                        "client_phone": sender_phone,
                        "client_avatar": sender.get("thumbnail") or sender.get("avatar_url") or "",
                        "client_email": sender.get("email"),
                        "contact_id": sender.get("id"),
                        "last_message": last_msg_content,
                        "labels": conv.get("labels", []),
                        "assignee": conv.get("meta", {}).get("assignee") or conv.get("assignee")
                    })

                # Deduplicação defensiva por telefone/contato na mesma conta
                if st_norm == "open" and len(convs) > 1:
                    unique_convs = []
                    seen_targets = {}
                    to_auto_resolve = []
                    for c_item in convs:
                        phone_digits = re.sub(r'[^0-9]', '', str(c_item.get("client_phone") or ""))
                        target_key = phone_digits[-8:] if len(phone_digits) >= 8 else (f"cid_{c_item.get('contact_id')}" if c_item.get('contact_id') else None)

                        if not target_key:
                            unique_convs.append(c_item)
                            continue

                        if target_key in seen_targets:
                            prev_idx = seen_targets[target_key]
                            prev_item = unique_convs[prev_idx]
                            curr_time = c_item.get("last_activity_at") or 0
                            prev_time = prev_item.get("last_activity_at") or 0
                            curr_id = c_item.get("id") or 0
                            prev_id = prev_item.get("id") or 0

                            if (curr_time > prev_time) or (curr_time == prev_time and curr_id > prev_id):
                                to_auto_resolve.append(prev_id)
                                unique_convs[prev_idx] = c_item
                            else:
                                to_auto_resolve.append(curr_id)
                        else:
                            seen_targets[target_key] = len(unique_convs)
                            unique_convs.append(c_item)

                    if to_auto_resolve:
                        for old_cid in to_auto_resolve:
                            if old_cid:
                                logger.info(f"[CENTRAL DEDUP] Resolvendo conversa duplicada residual #{old_cid} na Conta {acc_id}.")
                                asyncio.create_task(
                                    chatwoot_service.toggle_conversation_status(old_cid, status="resolved", account_id=acc_id)
                                )
                    convs = unique_convs

                _LAST_KNOWN_ACCOUNT_CONVS[acc_id] = convs
                return area_key, convs
            except Exception as e:
                logger.error(f"[CENTRAL API] Erro ao carregar conversas conta {acc_id} ({area_key}): {e}")
                fallback_convs = _LAST_KNOWN_ACCOUNT_CONVS.get(acc_id, [])
                return area_key, fallback_convs

    conv_results = await asyncio.gather(
        *[_fetch_account_convs(area_key, acc_id) for area_key, acc_id in contas_permitidas.items()]
    )
    for area_key, convs in conv_results:
        counts_per_area[area_key] = len(convs) if st_norm == "open" else counts_per_area.get(area_key, 0)
        if area_norm == "ALL" or area_key == area_norm:
            all_conversations.extend(convs)

    # Deduplicação defensiva global entre setores (1 atendimento ativo por cliente)
    if st_norm == "open" and len(all_conversations) > 1:
        global_unique = []
        seen_global = {}
        to_auto_resolve_global = []

        for c_item in all_conversations:
            phone_digits = re.sub(r'[^0-9]', '', str(c_item.get("client_phone") or ""))
            target_key = phone_digits[-8:] if len(phone_digits) >= 8 else None

            if not target_key:
                global_unique.append(c_item)
                continue

            if target_key in seen_global:
                prev_idx = seen_global[target_key]
                prev_item = global_unique[prev_idx]
                curr_time = c_item.get("last_activity_at") or 0
                prev_time = prev_item.get("last_activity_at") or 0
                curr_id = c_item.get("id") or 0
                prev_id = prev_item.get("id") or 0

                if (curr_time > prev_time) or (curr_time == prev_time and curr_id > prev_id):
                    to_auto_resolve_global.append((prev_item.get("id"), prev_item.get("account_id"), prev_item.get("area_key")))
                    global_unique[prev_idx] = c_item
                else:
                    to_auto_resolve_global.append((c_item.get("id"), c_item.get("account_id"), c_item.get("area_key")))
            else:
                seen_global[target_key] = len(global_unique)
                global_unique.append(c_item)

        if to_auto_resolve_global:
            for old_cid, old_acc, old_area in to_auto_resolve_global:
                if old_cid and old_acc:
                    logger.info(f"[CENTRAL GLOBAL DEDUP] Resolvendo conversa residual inter-setorial #{old_cid} na Conta #{old_acc} ({old_area}).")
                    asyncio.create_task(
                        chatwoot_service.toggle_conversation_status(old_cid, status="resolved", account_id=old_acc)
                    )
                    if old_area in counts_per_area and counts_per_area[old_area] > 0:
                        counts_per_area[old_area] -= 1
            all_conversations = global_unique

    counts_per_area["ALL"] = sum(v for k, v in counts_per_area.items() if k != "ALL")
    all_conversations.sort(key=lambda x: x.get("last_activity_at") or 0, reverse=True)

    areas_permitidas = [
        {
            "key": k,
            "nome": MAPA_NOMES_AREAS.get(k, k.capitalize()),
            "count": counts_per_area.get(k, 0)
        }
        for k in contas_permitidas.keys()
    ]

    res_data = {
        "status": "success",
        "conversations": all_conversations,
        "areas_permitidas": areas_permitidas,
        "counts_per_area": counts_per_area,
        "user_name": user_name,
        "is_admin": user_is_admin
    }
    _CONVERSAS_CACHE[cache_key] = (now, res_data)
    return res_data
