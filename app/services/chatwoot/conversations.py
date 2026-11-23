"""
Operações de Conversas no Chatwoot
Central de Atendimento - Janio Pontes Contabilidade
"""
import re
import time
import logging
from typing import Optional, List, Dict, Any

from app.core.config import settings
from .helpers import (
    _phones_match,
    _get_phone_search_variants,
    extract_conversations_payload
)

logger = logging.getLogger(__name__)


class ChatwootConversationsMixin:
    """
    Mixin para criação, localização, transições de status e atribuição de conversas no Chatwoot.
    """

    async def get_or_create_conversation(
        self,
        contact_id: int,
        account_id: Optional[int] = None,
        inbox_id: Optional[int] = None
    ) -> Optional[int]:
        """
        Obtém ou cria uma conversa para o contato no inbox da conta solicitada.
        """
        target_account = account_id or self.account_id
        target_inbox = inbox_id or settings.CHATWOOT_INBOX_ID

        # Listar conversas do contato
        conversations = await self._request("GET", f"contacts/{contact_id}/conversations", account_id=target_account)
        if conversations:
            payload_convs = []
            if isinstance(conversations, list):
                payload_convs = conversations
            elif isinstance(conversations, dict):
                if "payload" in conversations and isinstance(conversations["payload"], list):
                    payload_convs = conversations["payload"]
                elif "data" in conversations:
                    if isinstance(conversations["data"], list):
                        payload_convs = conversations["data"]
                    elif isinstance(conversations["data"], dict) and "payload" in conversations["data"] and isinstance(conversations["data"]["payload"], list):
                        payload_convs = conversations["data"]["payload"]

            if payload_convs:
                # Prioridade 1: Retorna a conversa que já estiver aberta/pendente no inbox correto daquela conta
                for conv in payload_convs:
                    conv_inbox = conv.get("inbox_id")
                    conv_status = conv.get("status")
                    if conv_inbox is not None and str(conv_inbox) == str(target_inbox) and conv_status != "resolved":
                        return conv.get("id")

                # Prioridade 2: Se já existe conversa anterior no inbox (mesmo resolvida), reabre com status 'open'
                # Isso evita que o Chatwoot rejeite criação de conversas duplicadas no mesmo canal WhatsApp
                for conv in payload_convs:
                    conv_inbox = conv.get("inbox_id")
                    conv_id = conv.get("id")
                    if conv_inbox is not None and str(conv_inbox) == str(target_inbox) and conv_id:
                        logger.info(f"[CHATWOOT SERVICE] Reabrindo conversa #{conv_id} na Conta #{target_account} (Inbox #{target_inbox})")
                        await self.toggle_conversation_status(conv_id, status="open", account_id=target_account)
                        return conv_id

        # Criar nova conversa no inbox correto da conta (apenas quando não há histórico prévio)
        conv_data = {
            "inbox_id": target_inbox,
            "contact_id": contact_id,
            "status": "open"
        }
        new_conv = await self._request("POST", "conversations", conv_data, account_id=target_account)
        if new_conv and isinstance(new_conv, dict):
            conv_id = (
                new_conv.get("id") or
                (new_conv.get("payload") if isinstance(new_conv.get("payload"), dict) else {}).get("id") or
                (new_conv.get("data") if isinstance(new_conv.get("data"), dict) else {}).get("id")
            )
            if not conv_id and isinstance(new_conv.get("payload"), dict):
                sub = new_conv["payload"].get("conversation")
                if isinstance(sub, dict):
                    conv_id = sub.get("id")
            if conv_id:
                return conv_id

        logger.error(f"[CHATWOOT SERVICE] Falha ao obter/criar conversa para contact_id={contact_id}, account_id={target_account}, inbox_id={target_inbox}. Resposta: {new_conv}")
        return None

    async def find_conversation_by_phone(
        self,
        phone_number: str,
        account_id: int,
        only_open: bool = False
    ) -> Optional[int]:
        """
        Busca uma conversa existente (priorizando status open/pending) para um determinado telefone em uma conta do Chatwoot,
        testando todas as variações possíveis de telefone.
        Se only_open=True, retorna estritamente uma conversa aberta/pendente.
        """
        if not phone_number:
            return None
        try:
            search_queries = _get_phone_search_variants(phone_number)
            found_contact_ids = set()
            for query in search_queries:
                safe_query = query.replace('+', '%2B') if query.startswith('+') else query
                res = await self._request("GET", f"contacts/search?q={safe_query}", account_id=account_id)
                payload = extract_conversations_payload(res)
                if payload and isinstance(payload, list):
                    for c in payload:
                        if isinstance(c, dict):
                            c_phone = c.get("phone_number")
                            if not c_phone or _phones_match(c_phone, phone_number):
                                found_contact_ids.add(c.get("id"))

            for contact_id in found_contact_ids:
                c_convs = await self._request("GET", f"contacts/{contact_id}/conversations", account_id=account_id)
                convs_list = extract_conversations_payload(c_convs)
                if convs_list and isinstance(convs_list, list):
                    for conv in convs_list:
                        if isinstance(conv, dict) and conv.get("status") in ("open", "pending"):
                            return conv.get("id")
                    if not only_open and len(convs_list) > 0 and isinstance(convs_list[0], dict):
                        return convs_list[0].get("id")
        except Exception as e:
            logger.error(f"[FIND CONV ERROR] Erro ao buscar conversa para {phone_number} na conta {account_id}: {e}")
        return None

    async def find_latest_conversation_by_phone(
        self,
        phone_number: str,
        account_id: int,
        max_age_seconds: int = 86400
    ) -> Optional[dict]:
        """
        Localiza a conversa mais recente para um determinado telefone em uma conta do Chatwoot.
        Retorna dicionário contendo id, status, activity_time e se está dentro da janela recente (max_age_seconds).
        Prioriza status open/pending. Se todas forem resolved, verifica se a última atividade ocorreu dentro de max_age_seconds.
        """
        if not phone_number:
            return None
        try:
            now_ts = int(time.time())
            search_queries = _get_phone_search_variants(phone_number)
            found_contact_ids = set()
            for query in search_queries:
                safe_query = query.replace('+', '%2B') if query.startswith('+') else query
                res = await self._request("GET", f"contacts/search?q={safe_query}", account_id=account_id)
                payload = extract_conversations_payload(res)
                if payload and isinstance(payload, list):
                    for c in payload:
                        if isinstance(c, dict):
                            c_phone = c.get("phone_number")
                            if not c_phone or _phones_match(c_phone, phone_number):
                                found_contact_ids.add(c.get("id"))

            all_candidates = []
            for contact_id in found_contact_ids:
                c_convs = await self._request("GET", f"contacts/{contact_id}/conversations", account_id=account_id)
                convs_list = extract_conversations_payload(c_convs)
                if convs_list and isinstance(convs_list, list):
                    for conv in convs_list:
                        if isinstance(conv, dict) and conv.get("id"):
                            act_ts = conv.get("last_activity_at") or conv.get("timestamp") or conv.get("created_at") or 0
                            if isinstance(act_ts, (str, float)):
                                from app.services.central_atendimento.helpers import _parse_timestamp
                                act_ts = _parse_timestamp(act_ts)
                            all_candidates.append({
                                "id": conv["id"],
                                "status": conv.get("status", "open"),
                                "activity_time": act_ts,
                                "can_reply": conv.get("can_reply", True)
                            })

            if not all_candidates:
                return None

            # 1. Se existir aberta ou pendente, prioriza imediatamente
            open_convs = [c for c in all_candidates if c["status"] in ("open", "pending")]
            if open_convs:
                open_convs.sort(key=lambda x: x["activity_time"], reverse=True)
                top = open_convs[0]
                return {
                    "id": top["id"],
                    "status": top["status"],
                    "activity_time": top["activity_time"],
                    "is_open": True,
                    "is_recent": True,
                    "can_reply": top.get("can_reply", True)
                }

            # 2. Se todas forem resolved, seleciona a que teve atividade mais recente
            all_candidates.sort(key=lambda x: x["activity_time"], reverse=True)
            top = all_candidates[0]
            age_seconds = now_ts - top["activity_time"] if top["activity_time"] > 0 else 99999999
            is_recent = 0 <= age_seconds <= max_age_seconds
            return {
                "id": top["id"],
                "status": top["status"],
                "activity_time": top["activity_time"],
                "is_open": False,
                "is_recent": is_recent,
                "can_reply": top.get("can_reply", True)
            }

        except Exception as e:
            logger.error(f"[FIND LATEST CONV ERROR] Erro ao buscar conversa mais recente para {phone_number} na conta {account_id}: {e}")
        return None

    async def ensure_main_account_bot_lock(
        self,
        phone_number: str,
        customer_name: Optional[str] = None,
        agent_email: Optional[str] = None,
        agent_id: Optional[int] = None
    ) -> Optional[int]:
        """
        Garante que apenas a conversa mais recente do contato na Conta 1 (Principal) esteja ABERTA (status="open")
        com agente humano atribuído e etiquetas ['sistema', 'proativo'], encerrando (resolved) quaisquer conversas
        antigas/históricas do contato na Conta 1. Isso desativa o Agent Bot (Typebot) sem inflar a caixa de entrada.
        """
        if not phone_number:
            return None
        try:
            main_acc = settings.CHATWOOT_ACCOUNT_ID
            main_inbox = settings.CHATWOOT_INBOX_ID
            variants = _get_phone_search_variants(phone_number)

            # 1. Encontrar todos os IDs de contato na Conta 1 que batem com esse telefone
            found_contact_ids = set()
            for query in variants:
                safe_q = query.replace('+', '%2B') if query.startswith('+') else query
                res = await self._request("GET", f"contacts/search?q={safe_q}", account_id=main_acc)
                payload = extract_conversations_payload(res)
                if payload and isinstance(payload, list):
                    for c in payload:
                        if isinstance(c, dict):
                            c_phone = c.get("phone_number")
                            if not c_phone or _phones_match(c_phone, phone_number):
                                found_contact_ids.add(c.get("id"))
                if len(found_contact_ids) >= 3:
                    break

            # Se não encontrou nenhum contato, cria ou obtém via get_or_create_contact
            if not found_contact_ids:
                clean_digits = re.sub(r'[^0-9]', '', phone_number)
                email_fallback = f"contato_{clean_digits}@janiopontes.com.br"
                c_id = await self.get_or_create_contact(
                    name=customer_name or "Cliente WhatsApp",
                    email=email_fallback,
                    phone_number=phone_number,
                    account_id=main_acc,
                    inbox_id=main_inbox
                )
                if c_id:
                    found_contact_ids.add(c_id)

            if not found_contact_ids:
                return None

            target_conv_id = None
            all_inbox_convs = []

            # 2. Coletar todas as conversas do contato na inbox da Conta 1
            for c_id in found_contact_ids:
                conversations = await self._request("GET", f"contacts/{c_id}/conversations", account_id=main_acc)
                payload_convs = extract_conversations_payload(conversations) if conversations else []

                if payload_convs and isinstance(payload_convs, list):
                    for c in payload_convs:
                        if isinstance(c, dict) and str(c.get("inbox_id")) == str(main_inbox):
                            all_inbox_convs.append(c)

            if all_inbox_convs:
                # Ordena da mais recente para a mais antiga pelo ID
                all_inbox_convs.sort(key=lambda x: x.get("id", 0), reverse=True)
                most_recent = all_inbox_convs[0]
                target_conv_id = most_recent.get("id")

                # Mantém APENAS a mais recente ABERTA com agente e etiqueta
                if target_conv_id:
                    await self.toggle_conversation_status(target_conv_id, status="open", account_id=main_acc)
                    if agent_id:
                        await self.assign_to_agent_id(target_conv_id, agent_id, account_id=main_acc)
                    elif agent_email:
                        await self.assign_to_default_agent(target_conv_id, agent_email=agent_email, account_id=main_acc)
                    else:
                        await self.assign_to_agent_id(target_conv_id, 12, account_id=main_acc)
                    await self.add_conversation_labels(target_conv_id, ["sistema", "proativo"], account_id=main_acc)

                # Encerra (resolved) TODAS as outras conversas anteriores/duplicadas na Conta 1
                for old_conv in all_inbox_convs[1:]:
                    old_cid = old_conv.get("id")
                    if old_cid and old_conv.get("status") in ("open", "pending", "bot"):
                        logger.info(f"[BOT LOCK CLEANUP] Encerrando conversa antiga #{old_cid} na Conta 1 para {phone_number}")
                        await self.toggle_conversation_status(old_cid, status="resolved", account_id=main_acc)
                        await self.add_conversation_labels(old_cid, [], account_id=main_acc)

            else:
                # Se não tem conversas para esse contact_id, cria exatamente uma aberta
                for c_id in found_contact_ids:
                    new_cid = await self.get_or_create_conversation(c_id, account_id=main_acc, inbox_id=main_inbox)
                    if new_cid:
                        target_conv_id = new_cid
                        await self.toggle_conversation_status(new_cid, status="open", account_id=main_acc)
                        if agent_id:
                            await self.assign_to_agent_id(new_cid, agent_id, account_id=main_acc)
                        elif agent_email:
                            await self.assign_to_default_agent(new_cid, agent_email=agent_email, account_id=main_acc)
                        else:
                            await self.assign_to_agent_id(new_cid, 12, account_id=main_acc)
                        await self.add_conversation_labels(new_cid, ["sistema", "proativo"], account_id=main_acc)
                        break

            return target_conv_id
        except Exception as e:
            logger.error(f"[BOT LOCK ERROR] Erro ao travar Typebot na Conta 1 para {phone_number}: {e}")
        return None

    async def resolve_other_conversations_for_phone(
        self,
        phone_number: str,
        keep_conversation_id: Optional[int] = None,
        account_id: int = 1
    ) -> int:
        """
        Encerra (status='resolved') todas as outras conversas abertas ou pendentes do mesmo número de telefone
        na conta especificada, garantindo a regra de unicidade estrita (apenas 1 atendimento ativo por contato).
        Se keep_conversation_id for 0 ou None, encerra todas as conversas ativas do contato naquela conta.
        """
        if not phone_number:
            return 0

        target_keep = keep_conversation_id if keep_conversation_id and keep_conversation_id > 0 else None
        closed_count = 0
        try:
            search_queries = _get_phone_search_variants(phone_number)
            found_contact_ids = set()
            for query in search_queries:
                safe_query = query.replace('+', '%2B') if query.startswith('+') else query
                res = await self._request("GET", f"contacts/search?q={safe_query}", account_id=account_id)
                payload = extract_conversations_payload(res)
                if payload and isinstance(payload, list):
                    for c in payload:
                        if isinstance(c, dict):
                            c_phone = c.get("phone_number")
                            if not c_phone or _phones_match(c_phone, phone_number):
                                found_contact_ids.add(c.get("id"))

            for c_id in found_contact_ids:
                c_convs = await self._request("GET", f"contacts/{c_id}/conversations", account_id=account_id)
                convs_list = extract_conversations_payload(c_convs)
                if convs_list and isinstance(convs_list, list):
                    for conv in convs_list:
                        if isinstance(conv, dict):
                            c_id_num = conv.get("id")
                            if c_id_num and (target_keep is None or c_id_num != target_keep) and conv.get("status") in ("open", "pending", "bot"):
                                msg_keep = f" mantendo #{target_keep} ativa" if target_keep else ""
                                logger.info(f"[UNISYNC] Encerrando conversa duplicada residual #{c_id_num} (Conta {account_id}){msg_keep}.")
                                await self.toggle_conversation_status(c_id_num, status="resolved", account_id=account_id)
                                await self.add_conversation_labels(c_id_num, [], account_id=account_id)
                                closed_count += 1
        except Exception as e:
            logger.error(f"[UNISYNC ERRO] Erro ao encerrar conversas duplicadas na Conta {account_id}: {e}")

        return closed_count

    async def toggle_conversation_status(
        self,
        conversation_id: int,
        status: str = "open",
        account_id: Optional[int] = None
    ) -> bool:
        """
        Altera o status da conversa (ex: para 'open' ou 'resolved').
        O Chatwoot retorna {"payload": {"success": true, "current_status": "resolved"}} ou {"current_status": ...}.
        """
        result = await self._request("POST", f"conversations/{conversation_id}/toggle_status", {"status": status}, account_id=account_id)
        if not result:
            return False
        if isinstance(result, dict):
            if "error" in result or "errors" in result:
                logger.error(f"Erro do Chatwoot ao alternar status da conversa {conversation_id}: {result}")
                return False
            return True
        return bool(result)

    async def assign_to_default_agent(
        self,
        conversation_id: int,
        agent_email: Optional[str] = None,
        account_id: Optional[int] = None
    ) -> bool:
        """
        Busca o agente solicitado por e-mail na conta informada do Chatwoot e atribui a conversa.
        Caso nenhum agente específico seja encontrado, apenas move a conversa para 'open' sem forçar atribuições espúrias.
        """
        if not agent_email:
            return await self.toggle_conversation_status(conversation_id, "open", account_id=account_id)

        agent_id = await self.get_agent_by_email(email=agent_email, account_id=account_id)
        if agent_id:
            return await self.assign_to_agent_id(conversation_id, agent_id, account_id=account_id)

        return await self.toggle_conversation_status(conversation_id, "open", account_id=account_id)

    async def add_conversation_labels(
        self,
        conversation_id: int,
        labels: list[str],
        account_id: Optional[int] = None
    ) -> bool:
        """
        Adiciona etiquetas (labels) à conversa no Chatwoot para identificação visual.
        """
        result = await self._request("POST", f"conversations/{conversation_id}/labels", {"labels": labels}, account_id=account_id)
        return bool(result)

    async def assign_to_agent_id(
        self,
        conversation_id: int,
        agent_id: Optional[int],
        account_id: Optional[int] = None
    ) -> bool:
        """
        Atribui a conversa diretamente a um ID de agente específico (User) ou desatribui se agent_id for None/0.
        """
        logger.info(f"Atribuindo conversa {conversation_id} ao agente ID {agent_id} (Conta {account_id})")
        target_agent_id = agent_id if (agent_id and agent_id > 0) else None
        payload = {
            "assignee_id": target_agent_id
        }
        # Tenta endpoint oficial de assignments do Chatwoot (POST /conversations/{id}/assignments)
        result = await self._request("POST", f"conversations/{conversation_id}/assignments", payload, account_id=account_id)
        if not result:
            # Fallback para o endpoint PUT /conversations/{id}
            payload["status"] = "open"
            result = await self._request("PUT", f"conversations/{conversation_id}", payload, account_id=account_id)

        return bool(result and (isinstance(result, dict) or isinstance(result, list)))

    async def mark_conversation_as_read(
        self,
        conversation_id: int,
        account_id: Optional[int] = None
    ) -> bool:
        """
        Marca as mensagens da conversa como lidas no Chatwoot (update_last_seen), zerando o unread_count.
        """
        try:
            res = await self._request(
                "POST",
                f"conversations/{conversation_id}/update_last_seen",
                data={"agent_last_seen_at": int(time.time())},
                account_id=account_id
            )
            return bool(res)
        except Exception as e:
            logger.warning(f"Erro ao marcar conversa #{conversation_id} como lida: {e}")
            return False

    async def toggle_typing_status(
        self,
        conversation_id: int,
        typing_status: str = "on",
        account_id: Optional[int] = None
    ) -> bool:
        """
        Alterna o status de digitação ('on' ou 'off') na conversa para feedback em tempo real.
        """
        try:
            res = await self._request(
                "POST",
                f"conversations/{conversation_id}/toggle_typing_status",
                data={"typing_status": typing_status},
                account_id=account_id
            )
            return bool(res)
        except Exception as e:
            logger.debug(f"[Chatwoot] Erro ao alternar typing_status na conversa #{conversation_id}: {e}")
            return False

