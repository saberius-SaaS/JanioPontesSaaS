from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from typing import Optional, Any
import logging
import re
import time

from app.database import get_db
from app.core.config import settings
from app.models.cliente import Cliente
from app.models.contato import Contato
from app.core.chatwoot_service import (
    chatwoot_service,
    extract_phone_from_conversation,
    extract_phone_from_contact_info
)
from app.services.central_atendimento.lifecycle import lifecycle_service
from app.services.central_atendimento.command_service import command_service
from app.services.central_atendimento.diagnostic_service import diagnostic_service
from .schemas import StatusRequest, TransferirRequest, AtribuirAgenteRequest
from .helpers import (
    _obter_usuario_atual,
    _obter_contas_permitidas_usuario,
    _validar_permissao_conta,
    MAPA_NOMES_AREAS,
    _calcular_can_reply_conversa,
    _is_incoming_message,
    _is_outgoing_message,
    _is_template_message,
    formatar_mensagem_com_atendente,
    remover_cabecalho_atendente
)


logger = logging.getLogger(__name__)
router = APIRouter()

# Cache em memória por chave de filtro (TTL = 5 segundos)
_CONVERSAS_CACHE = {}
_CACHE_TTL = 6.0

# Cache em memória do mapa de telefones (últimos 8 dígitos -> Nome resolvido)
_TELEFONES_MAPA_CACHE: tuple[float, dict[str, str]] = (0.0, {})
_TELEFONES_MAPA_TTL = 30.0


def invalidar_cache_telefones_central() -> None:
    """Invalida o cache de telefones e nomes de clientes do SaaS."""
    global _TELEFONES_MAPA_CACHE
    _TELEFONES_MAPA_CACHE = (0.0, {})


def _obter_mapa_telefones_saas(db: Session, tenant_id=None) -> dict[str, dict[str, str]]:
    """
    Constrói um dicionário rápido em memória indexado pelos últimos 8 dígitos do telefone
    para resolver o nome do contato e empresa salva no SaaS com zero overhead.
    """
    global _TELEFONES_MAPA_CACHE
    now = time.time()
    cached_time, cached_map = _TELEFONES_MAPA_CACHE
    if now - cached_time < _TELEFONES_MAPA_TTL and cached_map:
        return cached_map

    mapa: dict[str, dict[str, str]] = {}
    try:
        # 1. Carregar Clientes ativos (para telefones da empresa e vínculo com contatos)
        q_cli = db.query(Cliente.id, Cliente.cliente, Cliente.nome_fantasia, Cliente.telefone).filter(
            or_(Cliente.status.is_(None), func.upper(Cliente.status) != "INATIVO")
        )
        if tenant_id:
            q_cli = q_cli.filter(Cliente.tenant_id == tenant_id)
        clientes = q_cli.all()

        mapa_empresas: dict[Any, str] = {}
        for c in clientes:
            empresa_nome = (c.nome_fantasia.strip() if c.nome_fantasia else None) or (c.cliente.strip() if c.cliente else "")
            if c.id:
                mapa_empresas[c.id] = empresa_nome
                mapa_empresas[str(c.id)] = empresa_nome

            # Telefones diretos da empresa
            if c.telefone and empresa_nome:
                for tel_part in re.split(r'[,;/]', str(c.telefone)):
                    d = re.sub(r'[^0-9]', '', tel_part)
                    if len(d) >= 8:
                        mapa[d[-8:]] = {
                            "name": empresa_nome,
                            "company": empresa_nome,
                            "display": empresa_nome
                        }

        # 2. Carregar Contatos (têm precedência sobre o telefone genérico da empresa)
        q_ct = db.query(Contato.nome, Contato.telefone, Contato.cliente_id)
        if tenant_id:
            q_ct = q_ct.filter(Contato.tenant_id == tenant_id)
        contatos = q_ct.all()

        for ct in contatos:
            if not ct.telefone or not ct.nome:
                continue
            nome_contato = ct.nome.strip()
            if not nome_contato:
                continue

            empresa = mapa_empresas.get(ct.cliente_id) or (mapa_empresas.get(str(ct.cliente_id)) if ct.cliente_id else None)
            nome_exibicao = f"{nome_contato} ({empresa})" if empresa else nome_contato

            for tel_part in re.split(r'[,;/]', str(ct.telefone)):
                d = re.sub(r'[^0-9]', '', tel_part)
                if len(d) >= 8:
                    mapa[d[-8:]] = {
                        "name": nome_contato,
                        "company": empresa or "",
                        "display": nome_exibicao
                    }

        _TELEFONES_MAPA_CACHE = (now, mapa)
    except Exception as e:
        logger.warning(f"[CENTRAL] Erro ao construir mapa de telefones do SaaS: {e}")

    return mapa


def _resolver_info_por_telefone(phone: str, mapa_telefones: dict[str, Any]) -> Optional[dict[str, str]]:
    """Recupera detalhes do contato e empresa salva no SaaS usando os últimos 8 dígitos do telefone."""
    if not phone or not mapa_telefones:
        return None
    d = re.sub(r'[^0-9]', '', str(phone))
    if len(d) >= 8:
        val = mapa_telefones.get(d[-8:])
        if isinstance(val, dict):
            return val
        if isinstance(val, str):
            m = re.match(r"^(.*?)\s*\((.*?)\)$", val)
            if m:
                return {"name": m.group(1).strip(), "company": m.group(2).strip(), "display": val}
            return {"name": val, "company": "", "display": val}
    return None


def _resolver_nome_por_telefone(phone: str, mapa_telefones: dict[str, Any]) -> Optional[str]:
    """Recupera o nome de exibição do contato salvo no SaaS usando os últimos 8 dígitos do telefone."""
    info = _resolver_info_por_telefone(phone, mapa_telefones)
    return info.get("display") if info else None


# Último estado válido conhecido por conta para garantir que nunca zere por oscilação de rede
_LAST_KNOWN_ACCOUNT_CONVS = {}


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
    Utiliza cache inteligente e persistência do último estado válido para estabilidade visual absoluta.
    """
    user = _obter_usuario_atual(request, db)
    contas_permitidas = _obter_contas_permitidas_usuario(user, db)
    user_name = user.nome if user else "Atendente"
    user_is_admin = (user.nivel in ("ADMIN", "MASTER")) if user else False
    user_id_str = str(user.id) if user else "anon"
    tenant_id = user.tenant_id if user else None
    mapa_telefones = _obter_mapa_telefones_saas(db, tenant_id=tenant_id)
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

    if area_norm != "ALL" and area_norm not in contas_permitidas:
        raise HTTPException(status_code=403, detail=f"Acesso negado: Você não possui permissão para acessar a pasta/área '{area_norm}'.")

    all_conversations = []
    # Busca 'open' em chamada única direta para reduzir carga no Chatwoot pela metade
    st_param = "open" if st_norm == "open" else st_norm
    counts_per_area = {k: 0 for k in contas_permitidas.keys()}
    counts_per_area["ALL"] = 0

    import asyncio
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
                    
                    # Resolução prioritária do contato e empresa com base no SaaS
                    info = _resolver_info_por_telefone(sender_phone, mapa_telefones)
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


                    # Validação precisa e unificada da Janela 24h Meta
                    can_reply_val = _calcular_can_reply_conversa(conv_dict=conv)

                    # Identificar se a conversa é um início por template ou aguarda retorno do cliente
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
                
                # Deduplicação defensiva por telefone/contato na mesma conta (regra de unicidade estrita)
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

    # Deduplicação defensiva global entre setores (regra de unicidade estrita: 1 atendimento ativo por cliente)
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
            msg_encerramento = formatar_mensagem_com_atendente(
                content=MENSAGEM_PADRAO_ENCERRAMENTO,
                user=user,
                account_id=account_id
            )
            await chatwoot_service.send_message_with_attachments(
                conversation_id=conversation_id,
                content=msg_encerramento,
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
                chatwoot_service.registrar_ativo_departamento(phone, account_id, conversation_id)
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


@router.get("/conversas/{account_id}/{conversation_id}/diagnostico")
async def obter_diagnostico_conversa(
    account_id: int,
    conversation_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Retorna auditoria e diagnóstico técnico em tempo real da conversa:
    - Status de roteamento (Conta 1 x Setor)
    - Janela Meta 24h (can_reply)
    - Comparativo de mensagens entre contas e mensagens do cliente pendentes de injeção
    Disponível para perfis ADMIN e MASTER.
    """
    user = _obter_usuario_atual(request, db)
    db.close()
    return await diagnostic_service.diagnosticar_conversa(account_id, conversation_id, user)


@router.post("/conversas/{account_id}/{conversation_id}/recuperar")
async def recuperar_sincronizacao_conversa(
    account_id: int,
    conversation_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Executa ação corretiva imediata na conversa:
    - Injeta mensagens do cliente retidas na Conta 1 via Meta Webhook nativo
    - Reabre e destrava a janela 24h
    - Trava o bot na Conta 1 e atualiza cache em memória
    - Insere nota privada de auditoria para a equipe
    Disponível para perfis ADMIN e MASTER.
    """
    user = _obter_usuario_atual(request, db)
    db.close()
    resultado = await diagnostic_service.recuperar_conversa(account_id, conversation_id, user)
    _CONVERSAS_CACHE.clear()
    return resultado


@router.get("/conversas/{account_id}/{conversation_id}/sync-status")
async def obter_status_sincronizacao_conversa(
    account_id: int,
    conversation_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Retorna se existem mensagens pendentes da Conta 1 retidas para esta conversa,
    permitindo que a interface da Central alerte o atendente em tempo real.
    """
    user = _obter_usuario_atual(request, db)
    _validar_permissao_conta(user, account_id, db)
    db.close()

    return await diagnostic_service.verificar_status_sincronizacao(account_id, conversation_id)


@router.post("/conversas/{account_id}/{conversation_id}/sincronizar")
async def sincronizar_conversa_atendimento(
    account_id: int,
    conversation_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Executa a sincronização contextual de mensagens retidas na Conta 1 direto pelo chat,
    preservando data/hora original das mensagens.
    """
    user = _obter_usuario_atual(request, db)
    _validar_permissao_conta(user, account_id, db)
    db.close()

    resultado = await diagnostic_service.sincronizar_mensagens_retidas(account_id, conversation_id, user)
    _CONVERSAS_CACHE.clear()
    return resultado



