"""
Operações de Mensagens, Anexos e Templates Meta no Chatwoot
Central de Atendimento - Janio Pontes Contabilidade
"""
import httpx
import asyncio
import logging
import time
from typing import Optional, Dict, Any, List

from app.core.config import settings
from .helpers import _normalize_phone

logger = logging.getLogger(__name__)


class ChatwootMessagesMixin:
    """
    Mixin para envio e leitura de mensagens, anexos multimodais e templates HSM Meta Graph API.
    """
    _cached_whatsapp_creds: Optional[Dict[str, str]] = None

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
        return False

    async def send_notification(
        self,
        name: str,
        email: str,
        message: str,
        phone_number: Optional[str] = None,
        agent_email: Optional[str] = None
    ) -> bool:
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

    async def send_template_via_meta(
        self,
        phone_number: str,
        template_name: str,
        language: str,
        body_params: list,
        button_params: list = None,
        document_url: Optional[str] = None,
        document_filename: Optional[str] = None,
        inbox_id: Optional[int] = None,
        account_id: Optional[int] = None
    ) -> bool:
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
        start_time = time.time()

        for _ in range(max_iterations):
            if time.time() - start_time > 6.0:
                logger.info(f"[CHATWOOT] Paginação interrompida após 6s para proteger tempo de resposta ({len(messages)} msgs)")
                break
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
