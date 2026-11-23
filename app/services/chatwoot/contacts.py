"""
Operações de Contatos e Agentes no Chatwoot
Central de Atendimento - Janio Pontes Contabilidade
"""
import logging
from typing import Optional, Dict, Any

from app.core.config import settings
from .helpers import (
    _normalize_phone,
    _phones_match,
    _get_phone_search_variants,
    extract_conversations_payload
)

logger = logging.getLogger(__name__)


class ChatwootContactsMixin:
    """
    Mixin para sincronização, criação, busca e listagem de contatos e agentes no Chatwoot.
    """

    async def get_or_create_contact(
        self,
        name: str,
        email: str,
        phone_number: Optional[str] = None,
        account_id: Optional[int] = None,
        inbox_id: Optional[int] = None
    ) -> Optional[int]:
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
        payload_data = create_result.get("payload") if isinstance(create_result, dict) else None
        if isinstance(payload_data, dict) and payload_data.get("contact"):
            new_id = payload_data["contact"].get("id")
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

    async def get_agent_by_email(
        self,
        email: Optional[str] = None,
        user_name: Optional[str] = None,
        account_id: Optional[int] = None
    ) -> Optional[int]:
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
