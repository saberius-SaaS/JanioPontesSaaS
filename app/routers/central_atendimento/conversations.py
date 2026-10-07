from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from typing import Optional
import logging

from app.database import get_db
from app.core.config import settings
from app.core.chatwoot_service import (
    chatwoot_service,
    extract_phone_from_conversation,
    extract_phone_from_contact_info
)
from app.services.central_atendimento.lifecycle import lifecycle_service
from app.services.central_atendimento.command_service import command_service
import time
from .schemas import StatusRequest, TransferirRequest, AtribuirAgenteRequest
from .helpers import _obter_usuario_atual, _obter_contas_permitidas_usuario, _validar_permissao_conta, MAPA_NOMES_AREAS

logger = logging.getLogger(__name__)
router = APIRouter()

# Cache em memória para evitar rajadas repetidas no Chatwoot (TTL = 4 segundos)
_CONVERSAS_CACHE = {}
_CACHE_TTL = 4.0


@router.get("/conversas")
async def listar_conversas(
    request: Request,
    area: Optional[str] = "ALL",
    status_filter: Optional[str] = "open",
    query: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Lista conversas filtradas respeitando estritamente as permissões do departamento do usuário logado.
    Utiliza cache inteligente de curta duração (4s) para evitar sobrecarga no servidor Chatwoot.
    """
    user = _obter_usuario_atual(request, db)
    contas_permitidas = _obter_contas_permitidas_usuario(user, db)
    user_name = user.nome if user else "Atendente"
    user_is_admin = (user.nivel in ("ADMIN", "MASTER")) if user else False
    user_id_str = str(user.id) if user else "anon"
    db.close()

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

    if area_norm != "ALL":
        if area_norm not in contas_permitidas:
            raise HTTPException(status_code=403, detail=f"Acesso negado: Você não possui permissão para acessar a pasta/área '{area_norm}'.")
        target_accounts = {area_norm: contas_permitidas[area_norm]}
    else:
        target_accounts = contas_permitidas

    all_conversations = []
    statuses_to_fetch = [st_norm] if st_norm not in ("open", "all") else (["open", "pending"] if st_norm == "open" else ["all"])
    counts_per_area = {k: 0 for k in contas_permitidas.keys()}
    counts_per_area["ALL"] = 0

    import asyncio

    sem = asyncio.Semaphore(4)

    async def _fetch_account_convs(area_key: str, acc_id: int):
        async with sem:
            convs = []
            seen_ids = set()
            for st_param in statuses_to_fetch:
                try:
                    resp = await chatwoot_service._request("GET", f"conversations?status={st_param}", account_id=acc_id)
                    if not resp:
                        continue

                    if isinstance(resp, dict):
                        if "data" in resp and isinstance(resp["data"], dict):
                            payload_convs = resp["data"].get("payload") or []
                        else:
                            payload_convs = resp.get("payload") or []
                    elif isinstance(resp, list):
                        payload_convs = resp
                    else:
                        payload_convs = []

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
                        sender_name = sender.get("name") or "Cliente WhatsApp"
                        sender_phone = sender.get("phone_number") or ""
                        
                        if q_norm:
                            n = sender_name.lower()
                            p = sender_phone.lower()
                            if q_norm not in n and q_norm not in p:
                                continue

                        last_msg_content = ""
                        last_msg_time = conv.get("last_activity_at") or conv.get("timestamp") or 0
                        messages = conv.get("messages", [])
                        last_m = messages[-1] if messages else (conv.get("last_non_activity_message") or {})
                        if last_m:
                            last_msg_content = last_m.get("content") or ""

                        # Validação precisa da Janela 24h Meta
                        can_reply_val = conv.get("can_reply", True)
                        if can_reply_val is not False and last_m:
                            m_status = str(last_m.get("status") or "").lower()
                            c_attrs = last_m.get("content_attributes") or {}
                            ext_err = str(c_attrs.get("external_error") or "").lower()
                            if m_status == "failed" or "131047" in ext_err or "re-engagement" in ext_err:
                                can_reply_val = False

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
                    logger.error(f"[CENTRAL API] Erro ao carregar conversas conta {acc_id} ({area_key}): {e}")
            return area_key, convs

    conv_results = await asyncio.gather(
        *[_fetch_account_convs(area_key, acc_id) for area_key, acc_id in contas_permitidas.items()]
    )
    for area_key, convs in conv_results:
        counts_per_area[area_key] = len(convs) if st_norm == "open" else counts_per_area.get(area_key, 0)
        if area_norm == "ALL" or area_key == area_norm:
            all_conversations.extend(convs)

    counts_per_area["ALL"] = sum(counts_per_area.values())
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



@router.get("/agentes/{account_id}")
async def listar_agentes_da_conta(account_id: int, request: Request, db: Session = Depends(get_db)):
    """
    Retorna a lista de agentes cadastrados na conta especificada do Chatwoot após validar permissão de área.
    """
    user = _obter_usuario_atual(request, db)
    _validar_permissao_conta(user, account_id, db)
    db.close()

    res = await chatwoot_service._request("GET", "agents", account_id=account_id)
    if not res:
        return {"status": "success", "agents": []}

    agents_raw = res.get("payload", res) if isinstance(res, dict) else res
    if not isinstance(agents_raw, list):
        return {"status": "success", "agents": []}

    formatted = [
        {
            "id": a.get("id"),
            "name": a.get("name") or a.get("email") or "Agente",
            "email": a.get("email") or "",
            "role": a.get("role") or "agent"
        }
        for a in agents_raw if isinstance(a, dict)
    ]
    return {"status": "success", "agents": formatted}


@router.post("/conversas/{account_id}/{conversation_id}/atribuir-agente")
async def atribuir_agente_conversa(account_id: int, conversation_id: int, payload: AtribuirAgenteRequest, request: Request, db: Session = Depends(get_db)):
    """
    Atribui ou reatribui a conversa a um agente do mesmo setor (ou desatribui se agent_id for None/0).
    """
    user = _obter_usuario_atual(request, db)
    _validar_permissao_conta(user, account_id, db)
    db.close()

    sucesso = await chatwoot_service.assign_to_agent_id(conversation_id, payload.agent_id, account_id=account_id)
    if sucesso:
        _CONVERSAS_CACHE.clear()
        return {"status": "success", "agent_id": payload.agent_id}
    raise HTTPException(status_code=500, detail="Falha ao reatribuir agente no Chatwoot")


MENSAGEM_PADRAO_ENCERRAMENTO = (
    "Seu atendimento foi concluído! Agradecemos o contato. "
    "Caso precise de mais algum suporte ou tenha novas dúvidas, basta nos enviar uma mensagem por aqui."
)


@router.post("/conversas/{account_id}/{conversation_id}/status")
async def alterar_status_conversa(account_id: int, conversation_id: int, payload: StatusRequest, request: Request, db: Session = Depends(get_db)):
    """
    Altera o status da conversa (open, resolved, pending) com sincronização do ciclo de vida.
    Ao encerrar manualmente (status='resolved'), envia automaticamente a mensagem padrão de despedida ao cliente.
    """
    user = _obter_usuario_atual(request, db)
    _validar_permissao_conta(user, account_id, db)
    user_email = user.email if user else None
    user_nome = user.nome if user else "Atendente"
    db.close()

    # Envia mensagem padrão de encerramento antes de fechar a conversa (se solicitado)
    if payload.status == "resolved" and payload.enviar_mensagem_encerramento:
        try:
            agent_id = await chatwoot_service.get_agent_by_email(
                email=user_email,
                user_name=user_nome,
                account_id=account_id
            )
            await chatwoot_service.send_message_with_attachments(
                conversation_id=conversation_id,
                content=MENSAGEM_PADRAO_ENCERRAMENTO,
                is_private=False,
                agent_id=agent_id,
                account_id=account_id,
                sender_name=user_nome
            )
        except Exception as e:
            logger.warning(f"Não foi possível enviar mensagem padrão de encerramento na conversa {conversation_id}: {e}")

    sucesso = await chatwoot_service.toggle_conversation_status(conversation_id, status=payload.status, account_id=account_id)
    if sucesso:
        if payload.status == "resolved":
            await chatwoot_service.add_conversation_labels(conversation_id, [], account_id=account_id)
            if account_id != settings.CHATWOOT_ACCOUNT_ID:
                conv_details = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
                if conv_details:
                    c_dict = conv_details.get("payload") if isinstance(conv_details, dict) and "payload" in conv_details else conv_details
                    phone = extract_phone_from_conversation(c_dict)
                    if phone:
                        await lifecycle_service.sincronizar_encerramento_conta_principal(phone, origin_account_id=account_id)
        elif payload.status == "open":
            agent_id_conta = await chatwoot_service.get_agent_by_email(
                email=user_email,
                user_name=user_nome,
                account_id=account_id
            )
            agent_id_conta1 = await chatwoot_service.get_agent_by_email(
                email=user_email,
                user_name=user_nome,
                account_id=settings.CHATWOOT_ACCOUNT_ID
            )
            await lifecycle_service.garantir_conversa_aberta(
                conversation_id,
                account_id=account_id,
                agent_id=agent_id_conta,
                agent_email=user_email
            )
            
            # Trava o bot na Conta 1 buscando o telefone de forma robusta
            conv_details = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
            phone = None
            if conv_details:
                c_dict = conv_details.get("payload") if isinstance(conv_details, dict) and "payload" in conv_details else conv_details
                phone = extract_phone_from_conversation(c_dict)
                if not phone:
                    c_id = (c_dict.get("meta", {}).get("sender", {}).get("id") or 
                            c_dict.get("contact_inbox", {}).get("contact_id") or 
                            c_dict.get("contact", {}).get("id"))
                    if c_id:
                        c_info = await chatwoot_service._request("GET", f"contacts/{c_id}", account_id=account_id)
                        if c_info:
                            phone = extract_phone_from_contact_info(c_info)

            if phone:
                await lifecycle_service.travar_bot_conta_principal(
                    phone,
                    agent_id=agent_id_conta1,
                    agent_email=user_email
                )
        _CONVERSAS_CACHE.clear()
        return {"status": "success", "new_status": payload.status}
        
    raise HTTPException(status_code=500, detail="Falha ao alterar status da conversa no Chatwoot")



@router.post("/conversas/{account_id}/{conversation_id}/transferir")
async def transferir_conversa(account_id: int, conversation_id: int, payload: TransferirRequest, request: Request, db: Session = Depends(get_db)):
    """
    Transfere a conversa para outro setor (DIRETORIA, SOCIETARIO, PESSOAL, FISCAL, CONTABIL).
    """
    user = _obter_usuario_atual(request, db)
    _validar_permissao_conta(user, account_id, db)
    db.close()

    target_area = payload.target_area.upper().strip()
    if target_area not in settings.CHATWOOT_AREA_ACCOUNTS:
        raise HTTPException(status_code=400, detail=f"Área '{target_area}' é inválida.")

    tag = f"transferir_{target_area.lower()}"
    await chatwoot_service.add_conversation_labels(conversation_id, [tag], account_id=account_id)
    
    conv_details = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
    if conv_details:
        c_data = conv_details.get("payload", conv_details)
        c_data["labels"] = [tag]
        mock_payload = {
            "event": "conversation_updated",
            "account": {"id": account_id},
            "conversation": c_data
        }
        await command_service.processar_transferencia_por_etiqueta(mock_payload)
        _CONVERSAS_CACHE.clear()
        return {"status": "success", "target_area": target_area}

    raise HTTPException(status_code=500, detail="Falha ao processar transferência")


@router.post("/conversas/limpar-expiradas")
async def limpar_conversas_expiradas_on_demand(request: Request, db: Session = Depends(get_db)):
    """
    Executa sob demanda a varredura e encerramento automático de conversas
    com inatividade superior a 24 horas em todas as contas da Central de Atendimento.
    Disponível para administradores e operadores da Central.
    """
    user = _obter_usuario_atual(request, db)
    db.close()

    resultado = await lifecycle_service.executar_limpeza_conversas_expiradas(max_idle_hours=24)
    return {
        "status": "success",
        "message": f"Limpeza concluída: {resultado.get('total_encerradas', 0)} conversas inativas (+24h) foram encerradas.",
        "total_encerradas": resultado.get("total_encerradas", 0),
        "detalhes": resultado.get("detalhes_por_conta", {})
    }

