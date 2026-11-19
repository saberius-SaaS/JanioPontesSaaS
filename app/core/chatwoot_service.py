import httpx
import asyncio
import logging
import re
from typing import Optional, Dict, Any

from app.core.config import settings

logger = logging.getLogger(__name__)


def _normalize_phone(raw: str) -> Optional[str]:
    """Normaliza telefone para formato E.164 (+5534999999999)."""
    if not raw:
        return None
    digits = re.sub(r'[^0-9]', '', raw)
    if not digits:
        return None
    if digits.startswith('55') and len(digits) >= 12:
        return f'+{digits}'
    if len(digits) >= 10:
        return f'+55{digits}'
    return None


def _phones_match(a: Optional[str], b: Optional[str]) -> bool:
    """Compara dois telefones ignorando formatação e o 9º dígito móvel brasileiro."""
    if not a or not b:
        return False
    da = re.sub(r'[^0-9]', '', a)
    db = re.sub(r'[^0-9]', '', b)
    if not da or not db:
        return False
    if da == db:
        return True
    
    # Remover código do país 55 se ambos ou um possuir
    core_a = da[2:] if da.startswith('55') and len(da) in (12, 13) else da
    core_b = db[2:] if db.startswith('55') and len(db) in (12, 13) else db

    if core_a == core_b:
        return True

    # Se ambos têm DDD + número (10 ou 11 dígitos no core, ex: 34999721001 vs 3499721001)
    if len(core_a) in (10, 11) and len(core_b) in (10, 11):
        ddd_a = core_a[:2]
        ddd_b = core_b[:2]
        if ddd_a == ddd_b:
            num_a = core_a[2:]
            num_b = core_b[2:]
            if num_a == num_b:
                return True
            # Tratar 9º dígito no início do número móvel
            clean_num_a = num_a[1:] if len(num_a) == 9 and num_a.startswith('9') else num_a
            clean_num_b = num_b[1:] if len(num_b) == 9 and num_b.startswith('9') else num_b
            if clean_num_a == clean_num_b:
                return True

    # Comparação fallback nos últimos 8 dígitos + DDD
    if len(da) >= 10 and len(db) >= 10:
        if da[-8:] == db[-8:]:
            ddd1 = da[2:4] if da.startswith('55') and len(da) >= 12 else da[:2]
            ddd2 = db[2:4] if db.startswith('55') and len(db) >= 12 else db[:2]
            if ddd1 == ddd2:
                return True

    return False


def _get_phone_search_variants(phone_number: str) -> list[str]:
    """Retorna uma lista ordenada de variações de telefone para busca exaustiva no Chatwoot (apenas dígitos numéricos para evitar erro 500 no Chatwoot)."""
    if not phone_number:
        return []
    digits = re.sub(r'[^0-9]', '', str(phone_number))
    if not digits:
        return []
    variants = []
    
    # 1. Dígitos puros completos
    variants.append(digits)
    
    # 2. Formatações com/sem 55 e com/sem 9 (apenas numéricos)
    if digits.startswith("55") and len(digits) >= 12:
        without_55 = digits[2:]
        if without_55 not in variants:
            variants.append(without_55)
        if len(digits) == 13 and len(without_55) == 11 and without_55[2] == '9':
            without_9 = without_55[:2] + without_55[3:]
            if without_9 not in variants:
                variants.append(without_9)
            if f"55{without_9}" not in variants:
                variants.append(f"55{without_9}")
        elif len(digits) == 12 and len(without_55) == 10:
            with_9 = without_55[:2] + '9' + without_55[2:]
            if with_9 not in variants:
                variants.append(with_9)
            if f"55{with_9}" not in variants:
                variants.append(f"55{with_9}")
    elif len(digits) in (10, 11):
        if f"55{digits}" not in variants:
            variants.append(f"55{digits}")
        if len(digits) == 11 and digits[2] == '9':
            without_9 = digits[:2] + digits[3:]
            if without_9 not in variants:
                variants.append(without_9)
            if f"55{without_9}" not in variants:
                variants.append(f"55{without_9}")
        elif len(digits) == 10:
            with_9 = digits[:2] + '9' + digits[2:]
            if with_9 not in variants:
                variants.append(with_9)
            if f"55{with_9}" not in variants:
                variants.append(f"55{with_9}")

    # 3. Sufixos para busca em bancos legados
    if len(digits) >= 9 and digits[-9:] not in variants:
        variants.append(digits[-9:])
    if len(digits) >= 8 and digits[-8:] not in variants:
        variants.append(digits[-8:])

    # Deduplicar preservando a ordem de prioridade
    seen = set()
    dedup = []
    for v in variants:
        if v and v not in seen:
            seen.add(v)
            dedup.append(v)
    return dedup
def extract_conversations_payload(resp: Any) -> list:
    """Extrai lista de conversas independentemente do encapsulamento JSON retornado pelo Chatwoot (payload, data.payload, list)."""
    if not resp:
        return []
    if isinstance(resp, list):
        return resp
    if isinstance(resp, dict):
        if "data" in resp and isinstance(resp["data"], dict):
            if "payload" in resp["data"] and isinstance(resp["data"]["payload"], list):
                return resp["data"]["payload"]
            elif "data" in resp["data"] and isinstance(resp["data"]["data"], list):
                return resp["data"]["data"]
        if "payload" in resp and isinstance(resp["payload"], list):
            return resp["payload"]
        if "data" in resp and isinstance(resp["data"], list):
            return resp["data"]
def extract_phone_from_contact_info(c_info: Any) -> Optional[str]:
    """Extrai telefone de um objeto/resposta de contato do Chatwoot independentemente da estrutura JSON."""
    if not c_info or not isinstance(c_info, dict):
        return None
    if c_info.get("phone_number"):
        return c_info.get("phone_number")
    payload = c_info.get("payload")
    if isinstance(payload, dict):
        if payload.get("phone_number"):
            return payload.get("phone_number")
        contact = payload.get("contact")
        if isinstance(contact, dict) and contact.get("phone_number"):
            return contact.get("phone_number")
    elif isinstance(payload, list) and len(payload) > 0 and isinstance(payload[0], dict):
        if payload[0].get("phone_number"):
            return payload[0].get("phone_number")
    data = c_info.get("data")
    if isinstance(data, dict):
        if data.get("phone_number"):
            return data.get("phone_number")
        payload2 = data.get("payload")
        if isinstance(payload2, dict):
            if payload2.get("phone_number"):
                return payload2.get("phone_number")
            contact2 = payload2.get("contact")
            if isinstance(contact2, dict) and contact2.get("phone_number"):
                return contact2.get("phone_number")
    return None


def extract_phone_from_conversation(conv: Any) -> Optional[str]:
    """Extrai telefone de uma conversa do Chatwoot (via meta.sender, contact ou contact_inbox)."""
    if not conv or not isinstance(conv, dict):
        return None
    meta = conv.get("meta", {})
    if isinstance(meta, dict):
        sender = meta.get("sender", {})
        if isinstance(sender, dict) and sender.get("phone_number"):
            return sender.get("phone_number")
        phone_attr = meta.get("phone_number")
        if phone_attr:
            return phone_attr
    contact = conv.get("contact", {})
    if isinstance(contact, dict) and contact.get("phone_number"):
        return contact.get("phone_number")
    contact_inbox = conv.get("contact_inbox", {})
    if isinstance(contact_inbox, dict):
        c_sub = contact_inbox.get("contact", {})
        if isinstance(c_sub, dict) and c_sub.get("phone_number"):
            return c_sub.get("phone_number")
    return None


class ChatwootService:
    def __init__(self):
        self.base_url = settings.CHATWOOT_BASE_URL.rstrip('/')
        self.api_token = settings.CHATWOOT_API_TOKEN
        self.account_id = settings.CHATWOOT_ACCOUNT_ID
        
        self.headers = {
            "api-access-token": self.api_token,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        self._client: Optional[httpx.AsyncClient] = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            timeout_config = httpx.Timeout(connect=3.0, read=10.0, write=5.0, pool=10.0)
            limits = httpx.Limits(max_keepalive_connections=20, max_connections=50, keepalive_expiry=30.0)
            self._client = httpx.AsyncClient(timeout=timeout_config, limits=limits)
        return self._client

    async def _request(self, method: str, endpoint: str, data: Optional[Dict[str, Any]] = None, account_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
        if not self.api_token:
            logger.warning("Chatwoot API Token não configurado. Ignorando chamada.")
            return None
            
        acc_id = account_id or self.account_id
        url = f"{self.base_url}/api/v1/accounts/{acc_id}/{endpoint}"
        client = self._get_client()
        
        for attempt in range(1, 3):
            try:
                response = await client.request(method, url, headers=self.headers, json=data)
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as e:
                status_code = e.response.status_code
                if status_code in (502, 503, 504, 429) and attempt < 2:
                    await asyncio.sleep(0.3)
                    continue
                logger.error(f"Erro HTTP na API do Chatwoot ({url}): {status_code} - {e.response.text}")
                return None
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError, httpx.NetworkError) as e:
                if attempt < 2:
                    await asyncio.sleep(0.3)
                    continue
                logger.error(f"Erro na API do Chatwoot ({url}): {str(e)}")
                return None
            except Exception as e:
                logger.error(f"Erro na API do Chatwoot ({url}): {str(e)}")
                return None
        return None

    async def send_message_with_attachments(
        self,
        conversation_id: int,
        content: str = "",
        is_private: bool = False,
        agent_id: Optional[int] = None,
        account_id: Optional[int] = None,
        sender_name: Optional[str] = None,
        files: Optional[list] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Envia mensagem pública ou privada para a conversa no Chatwoot com suporte a uploads de anexos/imagens,
        incluindo retry automático contra oscilações e quedas temporárias de rede.
        """
        if not self.api_token:
            logger.warning("Chatwoot API Token não configurado. Ignorando chamada.")
            return None

        acc_id = account_id or self.account_id
        url = f"{self.base_url}/api/v1/accounts/{acc_id}/conversations/{conversation_id}/messages"

        headers = {
            "api-access-token": self.api_token,
            "Accept": "application/json"
        }

        form_data = {
            "content": content or "",
            "message_type": "outgoing",
            "private": "true" if is_private else "false"
        }
        if agent_id:
            form_data["user_id"] = str(agent_id)
        if sender_name:
            form_data["content_attributes[sender_name]"] = sender_name

        has_files = bool(files)
        timeout_config = httpx.Timeout(
            connect=5.0,
            read=30.0 if has_files else 15.0,
            write=20.0 if has_files else 10.0,
            pool=5.0
        )

        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            files_payload = []
            if files:
                for item in files:
                    # item é tupla: (filename, bytes_content, content_type)
                    files_payload.append(("attachments[]", item))

            async with httpx.AsyncClient(timeout=timeout_config) as client:
                try:
                    if files_payload:
                        response = await client.post(url, headers=headers, data=form_data, files=files_payload)
                    else:
                        json_headers = dict(headers)
                        json_headers["Content-Type"] = "application/json"
                        json_data = {
                            "content": content or "",
                            "message_type": "outgoing",
                            "private": is_private,
                            "content_attributes": {"sender_name": sender_name} if sender_name else {}
                        }
                        if agent_id:
                            json_data["user_id"] = agent_id
                        response = await client.post(url, headers=json_headers, json=json_data)

                    response.raise_for_status()
                    return response.json()
                except httpx.HTTPStatusError as e:
                    status_code = e.response.status_code
                    if status_code in (502, 503, 504, 429) and attempt < max_attempts:
                        delay = 0.5 * attempt
                        logger.warning(f"[CHATWOOT RETRY] Tentativa {attempt}/{max_attempts} falhou com HTTP {status_code} ({url}). Retentando em {delay}s...")
                        await asyncio.sleep(delay)
                        continue
                    logger.error(f"Erro HTTP na API do Chatwoot ao enviar anexo/mensagem ({url}): {status_code} - {e.response.text}")
                    return None
                except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.WriteTimeout, httpx.PoolTimeout, httpx.RemoteProtocolError, httpx.NetworkError) as e:
                    if attempt < max_attempts:
                        delay = 0.5 * attempt
                        logger.warning(f"[CHATWOOT RETRY] Tentativa {attempt}/{max_attempts} falhou por oscilação de rede ({str(e)}). Retentando em {delay}s...")
                        await asyncio.sleep(delay)
                        continue
                    logger.error(f"Erro de rede persistente na API do Chatwoot após {max_attempts} tentativas ({url}): {str(e)}")
                    return None
                except Exception as e:
                    logger.error(f"Erro inesperado na API do Chatwoot ao enviar anexo/mensagem ({url}): {str(e)}")
                    return None

        return None

    async def get_or_create_contact(self, name: str, email: str, phone_number: Optional[str] = None, account_id: Optional[int] = None, inbox_id: Optional[int] = None) -> Optional[int]:
        """
        Busca um contato por telefone no Chatwoot (em uma conta específica) usando múltiplas variações e retorna seu ID.
        Se não existir ou o telefone não bater, cria o contato com número normalizado.
        """
        normalized_phone = _normalize_phone(phone_number) if phone_number else None
        target_account = account_id or self.account_id
        
        # 1. Buscar exaustivamente por todas as variações de telefone ou e-mail
        search_queries = _get_phone_search_variants(phone_number) if phone_number else ([email] if email else [])
        for search_query in search_queries:
            safe_query = search_query.replace('+', '%2B') if search_query.startswith('+') else search_query
            search_result = await self._request("GET", f"contacts/search?q={safe_query}", account_id=target_account)
            payload = extract_conversations_payload(search_result)
            if payload and isinstance(payload, list):
                for contact in payload:
                    if isinstance(contact, dict):
                        contact_phone = contact.get("phone_number", "")
                        if (not normalized_phone) or _phones_match(contact_phone, phone_number):
                            contact_id = contact.get("id")
                            current_name = (contact.get("name") or "").strip()
                            logger.info(f"Contato encontrado na conta {target_account}: {current_name} (ID: {contact_id})")
                            # Se o nome atual for genérico e um nome específico foi informado, atualiza o contato no Chatwoot
                            if name and name not in ("Cliente WhatsApp", "Contato Chatwoot", "Cliente/Contato", "") and (current_name in ("Cliente WhatsApp", "Contato Chatwoot", "", None) or current_name.startswith("+")):
                                try:
                                    await self._request("PUT", f"contacts/{contact_id}", data={"name": name}, account_id=target_account)
                                    logger.info(f"Nome do contato #{contact_id} atualizado no Chatwoot de '{current_name}' para '{name}'")
                                except Exception as e:
                                    logger.warning(f"Não foi possível atualizar nome do contato #{contact_id} no Chatwoot: {e}")
                            return contact_id

        # 2. Criar novo contato com telefone normalizado
        contact_data = {
            "name": name,
            "email": email or f"cliente_{normalized_phone or 'sem_email'}@janiopontes.com.br",
        }
        if normalized_phone:
            contact_data["phone_number"] = normalized_phone
        elif phone_number:
            contact_data["phone_number"] = phone_number

        if inbox_id:
            contact_data["inbox_id"] = inbox_id

        create_result = await self._request("POST", "contacts", contact_data, account_id=target_account)
        if create_result and "payload" in create_result and create_result["payload"].get("contact"):
            new_id = create_result["payload"]["contact"].get("id")
            logger.info(f"Novo contato criado na conta {target_account}: {name} / {normalized_phone or phone_number} (ID: {new_id})")
            return new_id
            
        return None

    async def atualizar_contato_em_todas_as_contas(
        self,
        phone_number: str,
        new_name: str,
        email: Optional[str] = None
    ) -> int:
        """
        Atualiza o nome (e email se fornecido) do contato em todas as contas do Chatwoot (Conta 1 e Contas Setoriais)
        correspondente ao telefone informado.
        """
        if not phone_number or not new_name:
            return 0

        all_accounts = list(set([self.account_id] + list(settings.CHATWOOT_AREA_ACCOUNTS.values())))
        search_queries = _get_phone_search_variants(phone_number)
        updated_count = 0

        for acc_id in all_accounts:
            try:
                found_contact_id = None
                for query in search_queries:
                    safe_query = query.replace('+', '%2B') if query.startswith('+') else query
                    search_res = await self._request("GET", f"contacts/search?q={safe_query}", account_id=acc_id)
                    payload = extract_conversations_payload(search_res)
                    if payload and isinstance(payload, list):
                        for c in payload:
                            if isinstance(c, dict):
                                c_phone = c.get("phone_number", "")
                                if _phones_match(c_phone, phone_number):
                                    found_contact_id = c.get("id")
                                    break
                    if found_contact_id:
                        break

                if found_contact_id:
                    update_payload = {"name": new_name}
                    if email and "@" in email:
                        update_payload["email"] = email
                    res = await self._request("PUT", f"contacts/{found_contact_id}", data=update_payload, account_id=acc_id)
                    if res:
                        updated_count += 1
                        logger.info(f"[CHATWOOT CONTACT SYNC] Contato #{found_contact_id} na conta {acc_id} atualizado para '{new_name}'")
            except Exception as e:
                logger.warning(f"[CHATWOOT CONTACT SYNC] Falha ao atualizar contato na Conta #{acc_id}: {e}")

        return updated_count

    async def list_all_contacts(self, account_id: Optional[int] = None) -> list:
        """
        Lista todos os contatos cadastrados no Chatwoot para a conta informada (paginado).
        """
        target_account = account_id or self.account_id
        all_contacts = []
        page = 1
        max_pages = 200  # Suporta até 3.000 contatos por conta

        while page <= max_pages:
            res = await self._request("GET", f"contacts?page={page}", account_id=target_account)
            if not res or not isinstance(res, dict):
                break

            contacts_page = []
            if "payload" in res and isinstance(res["payload"], list):
                contacts_page = res["payload"]
            elif "data" in res and isinstance(res["data"], dict) and "payload" in res["data"]:
                contacts_page = res["data"]["payload"]

            if not contacts_page:
                break

            all_contacts.extend(contacts_page)

            # Verificar se retornou menos que o tamanho padrão de página (15)
            if len(contacts_page) < 15:
                break

            page += 1

        return all_contacts



    async def get_or_create_conversation(self, contact_id: int, account_id: Optional[int] = None, inbox_id: Optional[int] = None) -> Optional[int]:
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
                # Retorna a conversa que pertence ao inbox correto daquela conta
                for conv in payload_convs:
                    conv_inbox = conv.get("inbox_id")
                    conv_status = conv.get("status")
                    if conv_inbox is not None and str(conv_inbox) == str(target_inbox) and conv_status != "resolved":
                        return conv.get("id")

        # Criar nova conversa no inbox correto da conta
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

    async def find_conversation_by_phone(self, phone_number: str, account_id: int, only_open: bool = False) -> Optional[int]:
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
            import time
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


    async def send_message(self, conversation_id: int, content: str, agent_email: Optional[str] = None) -> bool:
        """
        Envia uma mensagem (outbound) em uma conversa existente.
        """
        msg_data = {
            "content": content,
            "message_type": "outgoing",
            "private": False
        }
        
        result = await self._request("POST", f"conversations/{conversation_id}/messages", msg_data)
        if result and result.get("id"):
            # Atribuir ao agente padrão e adicionar etiqueta de controle
            await self.assign_to_default_agent(conversation_id, agent_email=agent_email)
            await self.add_conversation_labels(conversation_id, ["sistema", "proativo"])
            return True
    async def mark_conversation_as_read(self, conversation_id: int, account_id: Optional[int] = None) -> bool:
        """
        Marca as mensagens da conversa como lidas no Chatwoot (update_last_seen), zerando o unread_count.
        """
        try:
            import time
            res = await self._request("POST", f"conversations/{conversation_id}/update_last_seen", data={"agent_last_seen_at": int(time.time())}, account_id=account_id)
            return bool(res)
        except Exception as e:
            logger.warning(f"Erro ao marcar conversa #{conversation_id} como lida: {e}")
            return False

    async def send_notification(self, name: str, email: str, message: str, phone_number: Optional[str] = None, agent_email: Optional[str] = None) -> bool:
        """
        Método de alto nível: Busca/cria contato, busca/cria conversa e envia a mensagem.
        """
        contact_id = await self.get_or_create_contact(name, email, phone_number)
        if not contact_id:
            logger.error(f"Falha ao obter/criar contato no Chatwoot para: {email}")
            return False
            
        conversation_id = await self.get_or_create_conversation(contact_id)
        if not conversation_id:
            logger.error(f"Falha ao obter/criar conversa no Chatwoot para contato ID: {contact_id}")
            return False
            
        return await self.send_message(conversation_id, message, agent_email=agent_email)

    _cached_whatsapp_creds: Optional[Dict[str, str]] = None

    def _extract_whatsapp_creds_from_inbox(self, ib: dict) -> Optional[Dict[str, str]]:
        if not ib or not isinstance(ib, dict):
            return None
        config = ib.get("provider_config") or (ib.get("channel", {}).get("provider_config")) or {}
        phone_id = config.get("phone_number_id") or ib.get("phone_number") or ib.get("channel", {}).get("phone_number") or ib.get("channel", {}).get("phone_number_id")
        api_key = config.get("api_key") or config.get("access_token") or ib.get("channel", {}).get("api_key") or ib.get("channel", {}).get("access_token")
        if phone_id and api_key:
            return {"phone_number_id": str(phone_id), "api_key": str(api_key)}
        return None

    async def _get_whatsapp_credentials(self, inbox_id: Optional[int] = None, account_id: Optional[int] = None) -> Optional[Dict[str, str]]:
        """Busca phone_number_id e api_key do inbox do WhatsApp no Chatwoot com fallback para Conta 1."""
        if self._cached_whatsapp_creds:
            return self._cached_whatsapp_creds

        target_inbox = inbox_id or settings.CHATWOOT_INBOX_ID
        target_account = account_id or self.account_id
        
        # 1. Tentar na conta e inbox informados
        resp = await self._request("GET", "inboxes", account_id=target_account)
        inboxes = []
        if resp:
            if isinstance(resp, list):
                inboxes = resp
            elif isinstance(resp, dict):
                inboxes = resp.get("payload") or resp.get("data") or []

        # Primeiro verifica o inbox específico da conta
        for ib in inboxes:
            if ib.get("id") == target_inbox:
                creds = self._extract_whatsapp_creds_from_inbox(ib)
                if creds:
                    self._cached_whatsapp_creds = creds
                    return creds

        # Depois verifica todos os inboxes da conta
        for ib in inboxes:
            creds = self._extract_whatsapp_creds_from_inbox(ib)
            if creds:
                self._cached_whatsapp_creds = creds
                return creds

        # 2. Fallback: Se não encontrou na conta departamental, busca na Conta 1 (Principal)
        if target_account != settings.CHATWOOT_ACCOUNT_ID:
            resp_main = await self._request("GET", "inboxes", account_id=settings.CHATWOOT_ACCOUNT_ID)
            inboxes_main = []
            if resp_main:
                if isinstance(resp_main, list):
                    inboxes_main = resp_main
                elif isinstance(resp_main, dict):
                    inboxes_main = resp_main.get("payload") or resp_main.get("data") or []

            for ib in inboxes_main:
                if ib.get("id") == settings.CHATWOOT_INBOX_ID:
                    creds = self._extract_whatsapp_creds_from_inbox(ib)
                    if creds:
                        self._cached_whatsapp_creds = creds
                        return creds

            for ib in inboxes_main:
                creds = self._extract_whatsapp_creds_from_inbox(ib)
                if creds:
                    self._cached_whatsapp_creds = creds
                    return creds
                
        logger.warning(f"[META API] Não foi possível obter credenciais do WhatsApp no Chatwoot (conta {target_account} / conta principal {settings.CHATWOOT_ACCOUNT_ID})")
        return None

    async def send_template_via_meta(self, phone_number: str, template_name: str, 
                                      language: str, body_params: list, 
                                      button_params: list = None,
                                      document_url: Optional[str] = None,
                                      document_filename: Optional[str] = None,
                                      inbox_id: Optional[int] = None,
                                      account_id: Optional[int] = None) -> bool:
        """Envia template diretamente pela API do WhatsApp Cloud (Meta Graph API) com suporte a botões e documentos."""
        creds = await self._get_whatsapp_credentials(inbox_id=inbox_id, account_id=account_id)
        if not creds:
            logger.warning("[META API] Credenciais não encontradas. Fallback para Chatwoot.")
            return False

        normalized = _normalize_phone(phone_number)
        if not normalized:
            logger.warning(f"[META API] Telefone inválido: {phone_number}")
            return False

        # Montar componentes no formato oficial da Meta
        components = []
        if document_url:
            doc_obj = {"link": document_url}
            if document_filename:
                doc_obj["filename"] = document_filename
            components.append({
                "type": "header",
                "parameters": [{"type": "document", "document": doc_obj}]
            })
        if body_params:
            components.append({
                "type": "body",
                "parameters": [{"type": "text", "text": str(p)} for p in body_params]
            })
        if button_params:
            for i, bp in enumerate(button_params):
                components.append({
                    "type": "button",
                    "sub_type": "url",
                    "index": str(i),
                    "parameters": [{"type": "text", "text": str(bp)}]
                })

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": normalized.replace("+", ""),
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language},
                "components": components
            }
        }

        url = f"https://graph.facebook.com/v21.0/{creds['phone_number_id']}/messages"
        headers = {
            "Authorization": f"Bearer {creds['api_key']}",
            "Content-Type": "application/json"
        }

        logger.warning(f"[META API] Enviando template '{template_name}' para {normalized} | payload={payload}")

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(url, headers=headers, json=payload, timeout=15.0)
                result = response.json()
                logger.warning(f"[META API] Resposta: {response.status_code} | {result}")
                if response.status_code == 200 and "messages" in result:
                    return True
                return False
            except Exception as e:
                logger.warning(f"[META API] Erro ao enviar template: {e}")
                return False

    async def send_template_notification(
        self, name: str, email: str, template_name: str,
        phone_number: Optional[str] = None, template_params: list = None,
        button_params: list = None, document_url: Optional[str] = None,
        document_filename: Optional[str] = None, agent_id: Optional[int] = None,
        agent_email: Optional[str] = None, agent_name: Optional[str] = None,
        account_id: Optional[int] = None, inbox_id: Optional[int] = None,
        contact_id: Optional[int] = None, conversation_id: Optional[int] = None
    ) -> bool:
        """
        Busca/cria contato e conversa, depois envia um template aprovado do WhatsApp.
        Tenta disparo direto via Meta Graph API primeiro para garantir entrega real no telefone.
        Se falhar ou não houver telefone, realiza fallback via API do Chatwoot.
        """
        target_account = account_id or self.account_id
        target_inbox = inbox_id or settings.CHATWOOT_INBOX_ID

        # Tentar obter agent_id pelo email do remetente caso não tenha sido informado diretamente
        if not agent_id and agent_email:
            agent_id = await self.get_agent_by_email(agent_email, account_id=target_account)

        sender_display_name = agent_name or (agent_email.split("@")[0].title() if agent_email else "Atendente")

        c_id = contact_id
        conv_id = conversation_id

        if phone_number:
            sucesso_meta = await self.send_template_via_meta(
                phone_number=phone_number, template_name=template_name,
                language="pt_BR", body_params=template_params or [],
                button_params=button_params, document_url=document_url,
                document_filename=document_filename,
                inbox_id=target_inbox, account_id=target_account
            )
            if not sucesso_meta and template_name == "entrega_documento_com_anexo":
                logger.warning("[META API] Template com anexo não aceito. Fallback seguro para entrega_documento...")
                template_name = "entrega_documento"
                sucesso_meta = await self.send_template_via_meta(
                    phone_number=phone_number, template_name=template_name,
                    language="pt_BR", body_params=template_params or [],
                    button_params=button_params, inbox_id=target_inbox, account_id=target_account
                )
            if sucesso_meta:
                # Registra a mensagem no Chatwoot para visibilidade dos atendentes
                if not c_id:
                    c_id = await self.get_or_create_contact(name, email, phone_number, account_id=target_account, inbox_id=target_inbox)
                if c_id and not conv_id:
                    conv_id = await self.get_or_create_conversation(c_id, account_id=target_account, inbox_id=target_inbox)
                if conv_id:
                    await self.assign_to_default_agent(conv_id, agent_email=agent_email, account_id=target_account)
                    await self.add_conversation_labels(conv_id, ["sistema", "proativo"], account_id=target_account)
                    preview = f"📱 [WhatsApp Enviado]\nTemplate: {template_name}"
                    if template_params:
                        preview += f"\nParâmetros: {', '.join(str(p) for p in template_params)}"
                    post_msg = {
                        "content": preview, "message_type": "outgoing", "private": True,
                        "content_attributes": {"sender_name": sender_display_name, "is_template_log": True}
                    }
                    if agent_id:
                        post_msg["user_id"] = agent_id
                    await self._request("POST", f"conversations/{conv_id}/messages", post_msg, account_id=target_account)
                return True

        # Templates sem botão ou sem disparo Meta direto: usar Chatwoot normalmente
        if not c_id:
            c_id = await self.get_or_create_contact(name, email, phone_number, account_id=target_account, inbox_id=target_inbox)
        if not c_id:
            logger.error(f"Falha ao obter/criar contato no Chatwoot para: {email}")
            return False
            
        if not conv_id:
            conv_id = await self.get_or_create_conversation(c_id, account_id=target_account, inbox_id=target_inbox)
        if not conv_id:
            logger.error(f"Falha ao obter/criar conversa no Chatwoot para contato ID: {c_id}")
            return False

        processed_params = {}
        if template_params:
            for i, p in enumerate(template_params, 1):
                processed_params[str(i)] = str(p)

        preview_text = f"📱 [Notificação Automática WhatsApp]\nTemplate: {template_name}"
        if template_params:
            preview_text += f"\nVariáveis preenchidas: {', '.join(str(p) for p in template_params)}"

        msg_data = {
            "content": preview_text,
            "message_type": "template",
            "content_attributes": {
                "sender_name": sender_display_name
            },
            "template_params": {
                "name": template_name,
                "language": "pt_BR",
                "processed_params": processed_params
            }
        }
        if agent_id:
            msg_data["user_id"] = agent_id
        
        result = await self._request("POST", f"conversations/{conv_id}/messages", msg_data, account_id=target_account)
        await self.assign_to_default_agent(conv_id, agent_email=agent_email, account_id=target_account)
        await self.add_conversation_labels(conv_id, ["sistema", "proativo"], account_id=target_account)
        logger.warning(f"[CHATWOOT TEMPLATE] Payload enviado: {msg_data}")
        logger.warning(f"[CHATWOOT TEMPLATE] Resposta da API: {result}")
        return bool(result and (isinstance(result, dict) and result.get("id")))

    async def get_agent_by_email(self, email: Optional[str] = None, user_name: Optional[str] = None, account_id: Optional[int] = None) -> Optional[int]:
        """
        Lista agentes da conta e encontra o ID correspondente ao e-mail ou nome (case-insensitive).
        Retorna None caso o usuário não seja encontrado na conta especificada.
        """
        res = await self._request("GET", "agents", account_id=account_id)
        if not res:
            return None

        agents = res.get("payload", res) if isinstance(res, dict) else res
        if not isinstance(agents, list):
            return None

        target_email = (email or "").strip().lower()
        email_prefix = target_email.split('@')[0] if target_email else ""
        target_name = (user_name or "").strip().lower()

        # 1. Tentar por e-mail exato
        if target_email:
            for agent in agents:
                if isinstance(agent, dict):
                    a_email = (agent.get("email") or "").strip().lower()
                    if a_email == target_email:
                        return agent.get("id")

        # 2. Tentar por nome do usuário ou prefixo do e-mail
        for agent in agents:
            if isinstance(agent, dict):
                a_name = (agent.get("name") or "").strip().lower()
                a_email = (agent.get("email") or "").strip().lower()
                if target_name and (target_name in a_name or a_name in target_name):
                    return agent.get("id")
                if email_prefix and (email_prefix in a_name or email_prefix in a_email):
                    return agent.get("id")

        return None

    async def get_sso_url(self, user_id: int) -> Optional[str]:
        """
        Gera um URL mágico de login para um usuário usando a Platform API.
        Requer CHATWOOT_PLATFORM_TOKEN.
        """
        if not settings.CHATWOOT_PLATFORM_TOKEN:
            logger.error("CHATWOOT_PLATFORM_TOKEN não configurado. Impossível gerar SSO.")
            return None

        url = f"{self.base_url}/platform/api/v1/users/{user_id}/login"
        headers = {
            "api-access-token": settings.CHATWOOT_PLATFORM_TOKEN,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

        async with httpx.AsyncClient() as client:
            try:
                response = await client.request("GET", url, headers=headers, timeout=10.0)
                response.raise_for_status()
                data = response.json()
                return data.get("url")
            except Exception as e:
                logger.error(f"Erro na Platform API do Chatwoot ({url}): {str(e)}")
                return None

    async def get_conversation_messages(
        self,
        conversation_id: int,
        account_id: Optional[int] = None,
        fetch_all: bool = True,
        max_messages: int = 200
    ) -> Optional[dict]:
        """
        Retorna o histórico completo de mensagens da conversa.
        Se fetch_all=True e a conversa possuir paginação ativa (>= 20 mensagens na página inicial),
        busca as páginas anteriores utilizando o cursor 'before' da API do Chatwoot para garantir
        que toda a conversa fique acessível e navegável na rolagem de tela da Central.
        """
        first_resp = await self._request("GET", f"conversations/{conversation_id}/messages", account_id=account_id)
        if not first_resp or not fetch_all:
            return first_resp

        if isinstance(first_resp, dict):
            messages = list(first_resp.get("payload") or [])
            is_dict = True
        elif isinstance(first_resp, list):
            messages = list(first_resp)
            is_dict = False
        else:
            return first_resp

        # Se retornou menos que 20 mensagens, a conversa é curta e já está completa
        if len(messages) < 20:
            return first_resp

        seen_ids = {m.get("id") for m in messages if isinstance(m, dict) and m.get("id") is not None}
        max_iterations = 8  # Até 8 páginas adicionais (cobrindo até 160-200 mensagens)

        for _ in range(max_iterations):
            if len(messages) >= max_messages:
                break

            valid_ids = [m.get("id") for m in messages if isinstance(m, dict) and isinstance(m.get("id"), int)]
            if not valid_ids:
                break
            oldest_id = min(valid_ids)

            prev_resp = await self._request(
                "GET",
                f"conversations/{conversation_id}/messages?before={oldest_id}",
                account_id=account_id
            )
            if not prev_resp:
                break

            prev_list = prev_resp.get("payload", []) if isinstance(prev_resp, dict) else (prev_resp if isinstance(prev_resp, list) else [])
            if not prev_list:
                break

            new_msgs_added = 0
            for pm in prev_list:
                if isinstance(pm, dict):
                    pm_id = pm.get("id")
                    if pm_id is not None and pm_id not in seen_ids:
                        seen_ids.add(pm_id)
                        messages.append(pm)
                        new_msgs_added += 1

            # Se não vieram novas mensagens ou página veio incompleta (< 20), chegou ao início do histórico
            if new_msgs_added == 0 or len(prev_list) < 20:
                break

        if is_dict:
            first_resp["payload"] = messages
            return first_resp
        return messages

    async def toggle_conversation_status(self, conversation_id: int, status: str = "open", account_id: Optional[int] = None) -> bool:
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

    async def assign_to_default_agent(self, conversation_id: int, agent_email: Optional[str] = None, account_id: Optional[int] = None) -> bool:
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

    async def add_conversation_labels(self, conversation_id: int, labels: list[str], account_id: Optional[int] = None) -> bool:
        """
        Adiciona etiquetas (labels) à conversa no Chatwoot para identificação visual.
        """
        result = await self._request("POST", f"conversations/{conversation_id}/labels", {"labels": labels}, account_id=account_id)
        return bool(result)

    async def assign_to_agent_id(self, conversation_id: int, agent_id: Optional[int], account_id: Optional[int] = None) -> bool:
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

    async def inject_incoming_whatsapp_message(
        self,
        inbox_phone_number: str,
        customer_phone: str,
        customer_name: str,
        content: str
    ) -> bool:
        """
        Envia um payload no formato oficial do Meta Webhook para o endpoint interno do Chatwoot
        (/webhooks/whatsapp/{inbox_phone_number}).
        Isso registra a mensagem como 'incoming' nativa do WhatsApp na caixa do departamento,
        abrindo a janela de 24 horas (can_reply: True) e liberando o uso de texto livre e templates Meta.
        """
        import time
        import uuid
        clean_inbox_phone = inbox_phone_number.replace("+", "").strip()
        clean_customer_phone = customer_phone.replace("+", "").strip()
        timestamp_str = str(int(time.time()))
        unique_suffix = f"{time.time_ns() % 1000000:06d}_{uuid.uuid4().hex[:6]}"
        wamid = f"wamid.INJECT_{timestamp_str}_{clean_customer_phone[-4:] if len(clean_customer_phone) >= 4 else '0000'}_{unique_suffix}"

        meta_payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "780714005032086",
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "metadata": {
                                    "display_phone_number": clean_inbox_phone,
                                    "phone_number_id": "1129018876968179"
                                },
                                "contacts": [
                                    {
                                        "profile": {
                                            "name": customer_name or "Cliente WhatsApp"
                                        },
                                        "wa_id": clean_customer_phone
                                    }
                                ],
                                "messages": [
                                    {
                                        "from": clean_customer_phone,
                                        "id": wamid,
                                        "timestamp": timestamp_str,
                                        "text": {
                                            "body": content or "Atendimento iniciado / Mensagem do cliente"
                                        },
                                        "type": "text"
                                    }
                                ]
                            },
                            "field": "messages"
                        }
                    ]
                }
            ]
        }

        url = f"{self.base_url}/webhooks/whatsapp/+{clean_inbox_phone}"
        logger.info(f"[META INJECTION] Injetando webhook Meta na inbox {inbox_phone_number} para cliente {customer_phone} (wamid: {wamid})...")

        client = self._get_client()
        try:
            res = await client.post(url, json=meta_payload, timeout=8.0)
            if res.status_code == 200:
                logger.info(f"[META INJECTION SUCESSO] Mensagem registrada na inbox {inbox_phone_number} (Janela 24h ativada).")
                return True
            else:
                logger.error(f"[META INJECTION ERRO] Chatwoot retornou HTTP {res.status_code}: {res.text}")
                return False
        except Exception as e:
            logger.error(f"[META INJECTION EXCEÇÃO] Erro ao injetar webhook Meta: {e}")
            return False

    async def get_account_report_summary(self, account_id: int, since: int, until: int) -> Optional[Dict[str, Any]]:
        """Busca resumo métrico oficial da conta no Chatwoot (conversas, mensagens, SLA/FRT e resoluções)."""
        endpoint = f"reports/summary?type=account&since={since}&until={until}"
        return await self._request("GET", endpoint, account_id=account_id)

    async def get_agent_report_summary(self, account_id: int, agent_id: int, since: int, until: int) -> Optional[Dict[str, Any]]:
        """Busca resumo métrico oficial de um agente específico no Chatwoot."""
        endpoint = f"reports/summary?type=agent&id={agent_id}&since={since}&until={until}"
        return await self._request("GET", endpoint, account_id=account_id)

    async def get_account_agents(self, account_id: int) -> list:
        """Busca lista de atendentes/agentes vinculados à conta no Chatwoot."""
        resp = await self._request("GET", "agents", account_id=account_id)
        if isinstance(resp, list):
            return resp
        if isinstance(resp, dict):
            if "payload" in resp and isinstance(resp["payload"], list):
                return resp["payload"]
            if "data" in resp and isinstance(resp["data"], list):
                return resp["data"]
        return []

    # Cache em memória para contornar restrições de permissão na Conta 1 e aceleração de roteamento departamental
    _recent_conversations_cache: Dict[int, Dict[str, Any]] = {}
    _last_account_1_conversation: Optional[Dict[str, Any]] = None
    _phone_active_dept_cache: Dict[str, Dict[str, Any]] = {}

    def registrar_conversa_cache(self, conv_id: int, data: dict) -> None:
        if conv_id and data:
            self._recent_conversations_cache[conv_id] = data

    def obter_conversa_cache(self, conv_id: int) -> Optional[dict]:
        return self._recent_conversations_cache.get(conv_id)

    def registrar_ultima_conta_1(self, data: dict) -> None:
        if data:
            self._last_account_1_conversation = data

    def obter_ultima_conta_1(self) -> Optional[dict]:
        return self._last_account_1_conversation

    def registrar_ativo_departamento(self, phone: Optional[str], account_id: int, conversation_id: int) -> None:
        """Registra a conversa de departamento ativa para um telefone no cache."""
        if not phone or not account_id or not conversation_id:
            return
        import time
        digits = re.sub(r'[^0-9]', '', str(phone))
        if digits:
            entry = {
                "account_id": account_id,
                "conversation_id": conversation_id,
                "timestamp": time.time()
            }
            self._phone_active_dept_cache[digits] = entry
            if digits.startswith("55") and len(digits) >= 12:
                self._phone_active_dept_cache[digits[2:]] = entry
            if len(digits) in (10, 11):
                self._phone_active_dept_cache[f"55{digits}"] = entry

    def obter_ativo_departamento(self, phone: Optional[str]) -> Optional[Dict[str, Any]]:
        """Retorna os dados da conversa de departamento ativa em cache (TTL 24h)."""
        if not phone:
            return None
        import time
        digits = re.sub(r'[^0-9]', '', str(phone))
        if not digits:
            return None
        entry = self._phone_active_dept_cache.get(digits)
        if not entry and digits.startswith("55") and len(digits) >= 12:
            entry = self._phone_active_dept_cache.get(digits[2:])
        if not entry and len(digits) in (10, 11):
            entry = self._phone_active_dept_cache.get(f"55{digits}")
        
        if entry:
            # Validade do cache: 24 horas (86400s)
            if time.time() - entry.get("timestamp", 0) < 86400:
                return entry
            else:
                self.limpar_ativo_departamento(phone)
        return None

    def limpar_ativo_departamento(self, phone: Optional[str]) -> None:
        """Limpa o registro de departamento ativo quando a conversa é encerrada/resolvida."""
        if not phone:
            return
        digits = re.sub(r'[^0-9]', '', str(phone))
        if digits:
            self._phone_active_dept_cache.pop(digits, None)
            if digits.startswith("55") and len(digits) >= 12:
                self._phone_active_dept_cache.pop(digits[2:], None)
            if len(digits) in (10, 11):
                self._phone_active_dept_cache.pop(f"55{digits}", None)

chatwoot_service = ChatwootService()
