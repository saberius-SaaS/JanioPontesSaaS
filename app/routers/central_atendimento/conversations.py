from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from typing import Optional
import logging

from app.database import get_db
from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service
from .schemas import StatusRequest, TransferirRequest, AtribuirAgenteRequest
from .helpers import _obter_usuario_atual, _obter_contas_permitidas_usuario, MAPA_NOMES_AREAS

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/conversas")
async def listar_conversas(
    request: Request,
    area: Optional[str] = "ALL",
    status_filter: Optional[str] = "open",
    query: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Lista conversas filtradas respeitando as permissões do usuário logado.
    """
    user = _obter_usuario_atual(request, db)
    contas_permitidas = _obter_contas_permitidas_usuario(user, db)

    if area and area.upper() in contas_permitidas:
        target_accounts = {area.upper(): contas_permitidas[area.upper()]}
    else:
        target_accounts = contas_permitidas

    all_conversations = []
    statuses_to_fetch = [status_filter] if status_filter not in ("open", "all") else (["open", "pending"] if status_filter == "open" else ["all"])

    for area_key, acc_id in target_accounts.items():
        try:
            seen_ids = set()
            for st_param in statuses_to_fetch:
                resp = await chatwoot_service._request("GET", f"conversations?status={st_param}", account_id=acc_id)
                if resp and "data" in resp and resp["data"].get("payload"):
                    payload_convs = resp["data"]["payload"]
                    for conv in payload_convs:
                        conv_id = conv.get("id")
                        if conv_id in seen_ids:
                            continue
                        seen_ids.add(conv_id)

                        c_status = conv.get("status")
                        if status_filter == "open" and c_status not in ("open", "pending"):
                            continue
                        elif status_filter != "all" and status_filter != "open" and c_status != status_filter:
                            continue

                        meta = conv.get("meta", {})
                        sender = meta.get("sender", {})
                        sender_name = sender.get("name") or "Cliente WhatsApp"
                        sender_phone = sender.get("phone_number") or ""
                        
                        if query and query.strip():
                            q = query.strip().lower()
                            n = sender_name.lower()
                            p = sender_phone.lower()
                            if q not in n and q not in p:
                                continue

                        last_msg_content = ""
                        last_msg_time = conv.get("last_activity_at") or conv.get("timestamp") or 0
                        messages = conv.get("messages", [])
                        if messages:
                            last_m = messages[-1]
                            last_msg_content = last_m.get("content") or ""

                        all_conversations.append({
                            "id": conv.get("id"),
                            "uuid": conv.get("uuid"),
                            "account_id": acc_id,
                            "inbox_id": conv.get("inbox_id"),
                            "area_key": area_key,
                            "area_nome": MAPA_NOMES_AREAS.get(area_key, area_key.capitalize()),
                            "status": c_status,
                            "unread_count": conv.get("unread_count", 0),
                            "can_reply": conv.get("can_reply", True),
                            "created_at": conv.get("created_at"),
                            "last_activity_at": last_msg_time,
                            "client_name": sender_name,
                            "client_phone": sender_phone,
                            "client_avatar": sender.get("thumbnail") or sender.get("avatar_url") or "",
                            "client_email": sender.get("email"),
                            "contact_id": sender.get("id"),
                            "last_message": last_msg_content,
                            "labels": conv.get("labels", []),
                            "assignee": conv.get("meta", {}).get("assignee") or conv.get("assignee")
                        })
        except Exception as e:
            logger.error(f"[CENTRAL API] Erro ao listar conversas da conta {acc_id} ({area_key}): {e}")

    all_conversations.sort(key=lambda x: x.get("last_activity_at") or 0, reverse=True)

    counts_per_area = {"ALL": 0}
    for k in contas_permitidas.keys():
        counts_per_area[k] = 0

    for area_key, acc_id in contas_permitidas.items():
        try:
            resp_c = await chatwoot_service._request("GET", "conversations?status=open", account_id=acc_id)
            if resp_c and "data" in resp_c and resp_c["data"].get("payload"):
                cnt = len(resp_c["data"]["payload"])
                counts_per_area[area_key] = cnt
                counts_per_area["ALL"] += cnt
        except Exception:
            pass

    areas_permitidas = [
        {
            "key": k,
            "nome": MAPA_NOMES_AREAS.get(k, k.capitalize()),
            "count": counts_per_area.get(k, 0)
        }
        for k in contas_permitidas.keys()
    ]

    return {
        "status": "success",
        "conversations": all_conversations,
        "areas_permitidas": areas_permitidas,
        "counts_per_area": counts_per_area,
        "user_name": user.nome if user else "Atendente",
        "is_admin": user.nivel in ("ADMIN", "MASTER") if user else True
    }


@router.get("/agentes/{account_id}")
async def listar_agentes_da_conta(account_id: int):
    """
    Retorna a lista de agentes cadastrados na conta especificada do Chatwoot.
    """
    agents = await chatwoot_service._request("GET", "agents", account_id=account_id)
    if not agents or not isinstance(agents, list):
        return {"status": "success", "agents": []}

    formatted = [
        {
            "id": a.get("id"),
            "name": a.get("name") or a.get("email") or "Agente",
            "email": a.get("email") or "",
            "role": a.get("role") or "agent"
        }
        for a in agents
    ]
    return {"status": "success", "agents": formatted}


@router.post("/conversas/{account_id}/{conversation_id}/atribuir-agente")
async def atribuir_agente_conversa(account_id: int, conversation_id: int, payload: AtribuirAgenteRequest):
    """
    Atribui ou reatribui a conversa a um agente do mesmo setor (ou desatribui se agent_id for None/0).
    """
    sucesso = await chatwoot_service.assign_to_agent_id(conversation_id, payload.agent_id, account_id=account_id)
    if sucesso:
        return {"status": "success", "agent_id": payload.agent_id}
    raise HTTPException(status_code=500, detail="Falha ao reatribuir agente no Chatwoot")


@router.post("/conversas/{account_id}/{conversation_id}/status")
async def alterar_status_conversa(account_id: int, conversation_id: int, payload: StatusRequest):
    """
    Altera o status da conversa (open, resolved, pending).
    """
    sucesso = await chatwoot_service.toggle_conversation_status(conversation_id, status=payload.status, account_id=account_id)
    if sucesso:
        if payload.status == "resolved":
            await chatwoot_service.add_conversation_labels(conversation_id, [], account_id=account_id)
            if account_id != settings.CHATWOOT_ACCOUNT_ID:
                from app.routers.webhook import sincronizar_encerramento_de_conversa
                conv_details = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
                if conv_details:
                    mock_payload = {
                        "event": "conversation_status_changed",
                        "account": {"id": account_id},
                        "conversation": conv_details.get("payload", conv_details),
                        "status": "resolved"
                    }
                    await sincronizar_encerramento_de_conversa(mock_payload)
        return {"status": "success", "new_status": payload.status}
        
    raise HTTPException(status_code=500, detail="Falha ao alterar status da conversa no Chatwoot")


@router.post("/conversas/{account_id}/{conversation_id}/transferir")
async def transferir_conversa(account_id: int, conversation_id: int, payload: TransferirRequest):
    """
    Transfere a conversa para outro setor (DIRETORIA, SOCIETARIO, PESSOAL, FISCAL, CONTABIL).
    """
    target_area = payload.target_area.upper().strip()
    if target_area not in settings.CHATWOOT_AREA_ACCOUNTS:
        raise HTTPException(status_code=400, detail=f"Área '{target_area}' é inválida.")

    tag = f"transferir_{target_area.lower()}"
    await chatwoot_service.add_conversation_labels(conversation_id, [tag], account_id=account_id)
    
    from app.routers.webhook import processar_transferencia_entre_contas
    conv_details = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
    if conv_details:
        c_data = conv_details.get("payload", conv_details)
        c_data["labels"] = [tag]
        mock_payload = {
            "event": "conversation_updated",
            "account": {"id": account_id},
            "conversation": c_data
        }
        await processar_transferencia_entre_contas(mock_payload)
        return {"status": "success", "target_area": target_area}

    raise HTTPException(status_code=500, detail="Falha ao processar transferência")
