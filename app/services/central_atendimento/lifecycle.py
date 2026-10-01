import logging
from typing import Optional
from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service, extract_conversations_payload, _phones_match

logger = logging.getLogger(__name__)


class ConversationLifecycleService:
    """
    Serviço centralizado para gestão do ciclo de vida das conversas no Chatwoot.
    Garante atomicidade e consistência de status, etiquetas anti-bot e atribuição de atendentes.
    """

    async def garantir_conversa_aberta(
        self,
        conversation_id: int,
        account_id: int,
        agent_email: Optional[str] = None,
        agent_id: Optional[int] = None
    ) -> bool:
        """
        Move a conversa para status 'open', aplica etiquetas de controle ['sistema', 'proativo']
        e atribui o agente responsável (ou agente padrão).
        """
        try:
            await chatwoot_service.toggle_conversation_status(conversation_id, status="open", account_id=account_id)
            if agent_id:
                await chatwoot_service.assign_to_agent_id(conversation_id, agent_id, account_id=account_id)
            else:
                await chatwoot_service.assign_to_default_agent(conversation_id, agent_email=agent_email, account_id=account_id)
            await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"], account_id=account_id)
            return True
        except Exception as e:
            logger.error(f"[LIFECYCLE] Erro ao abrir/rotular conversa #{conversation_id} na Conta {account_id}: {e}")
            return False

    async def travar_bot_conta_principal(
        self,
        phone_number: str,
        customer_name: Optional[str] = None
    ) -> Optional[int]:
        """
        Garante que a conversa correspondente na Conta 1 (Principal) esteja ABERTA com etiquetas
        proativo/sistema e agente atribuído, desativando o Agent Bot (Typebot) no Chatwoot.
        """
        return await chatwoot_service.ensure_main_account_bot_lock(phone_number, customer_name=customer_name)

    async def sincronizar_encerramento_conta_principal(
        self,
        phone_number: str,
        origin_account_id: int
    ) -> bool:
        """
        Quando uma conversa em um departamento (Contas 2 a 6) é resolvida pelo atendente,
        também encerra TODAS as conversas abertas/pendentes desse contato na Conta 1 para liberar o ciclo limpo.
        """
        main_account = settings.CHATWOOT_ACCOUNT_ID
        if not phone_number or origin_account_id == main_account:
            return False

        resolved_any = False
        try:
            # 1. Busca direta pelas conversas do contato na Conta 1
            search_query = phone_number.replace('+', '%2B') if phone_number.startswith('+') else phone_number
            res = await chatwoot_service._request("GET", f"contacts/search?q={search_query}", account_id=main_account)
            payload_contacts = extract_conversations_payload(res) if res else []
            if payload_contacts and isinstance(payload_contacts, list):
                for ct in payload_contacts:
                    if isinstance(ct, dict):
                        ct_phone = ct.get("phone_number")
                        if ct_phone and _phones_match(ct_phone, phone_number):
                            ct_id = ct.get("id")
                            if ct_id:
                                c_convs = await chatwoot_service._request("GET", f"contacts/{ct_id}/conversations", account_id=main_account)
                                convs_list = extract_conversations_payload(c_convs) if c_convs else []
                                if convs_list and isinstance(convs_list, list):
                                    for c_item in convs_list:
                                        if isinstance(c_item, dict) and c_item.get("status") in ("open", "pending", "bot"):
                                            m_id = c_item.get("id")
                                            logger.info(f"[LIFECYCLE] Encerrando conversa vinculada #{m_id} na Conta 1...")
                                            await chatwoot_service.toggle_conversation_status(m_id, status="resolved", account_id=main_account)
                                            await chatwoot_service.add_conversation_labels(m_id, [], account_id=main_account)
                                            resolved_any = True

            # 2. Fallback pela lista geral de conversas ativas na Conta 1
            main_convs = await chatwoot_service._request("GET", "conversations?status=all", account_id=main_account)
            payload_convs = extract_conversations_payload(main_convs) if main_convs else []
            if payload_convs and isinstance(payload_convs, list):
                for m_conv in payload_convs:
                    if isinstance(m_conv, dict) and m_conv.get("status") in ("open", "pending", "bot"):
                        m_phone = m_conv.get("meta", {}).get("sender", {}).get("phone_number")
                        if m_phone and _phones_match(m_phone, phone_number):
                            m_id = m_conv.get("id")
                            logger.info(f"[LIFECYCLE] Encerrando conversa vinculada (fallback) #{m_id} na Conta 1...")
                            await chatwoot_service.toggle_conversation_status(m_id, status="resolved", account_id=main_account)
                            await chatwoot_service.add_conversation_labels(m_id, [], account_id=main_account)
                            resolved_any = True

        except Exception as e:
            logger.error(f"[LIFECYCLE] Erro ao sincronizar encerramento na Conta 1: {e}")
        return resolved_any



lifecycle_service = ConversationLifecycleService()
