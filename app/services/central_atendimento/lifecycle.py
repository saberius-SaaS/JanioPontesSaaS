import logging
from typing import Optional
from app.core.config import settings
from app.core.chatwoot_service import (
    chatwoot_service,
    extract_conversations_payload,
    _phones_match,
    extract_phone_from_conversation,
    extract_phone_from_contact_info
)

logger = logging.getLogger(__name__)


class ConversationLifecycleService:
    """
    Serviço centralizado para gestão do ciclo de vida das conversas no Chatwoot.
    Garante atomicidade e consistência de status, etiquetas anti-bot, atribuição de atendentes
    e unicidade de atendimento por contato (encerrando conversas duplicadas/anteriores).
    """

    async def garantir_conversa_aberta(
        self,
        conversation_id: int,
        account_id: int,
        agent_email: Optional[str] = None,
        agent_id: Optional[int] = None,
        phone_number: Optional[str] = None
    ) -> bool:
        """
        Move a conversa para status 'open', aplica etiquetas de controle ['sistema', 'proativo'],
        atribui o agente responsável e garante o encerramento de qualquer outra conversa duplicada
        do mesmo contato na mesma conta/setor (regra de unicidade estrita).
        """
        try:
            await chatwoot_service.toggle_conversation_status(conversation_id, status="open", account_id=account_id)
            if agent_id:
                await chatwoot_service.assign_to_agent_id(conversation_id, agent_id, account_id=account_id)
            else:
                await chatwoot_service.assign_to_default_agent(conversation_id, agent_email=agent_email, account_id=account_id)
            await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"], account_id=account_id)

            # Unicidade estrita: encerrar qualquer outra conversa aberta/pendente para este contato nesta conta
            phone = phone_number
            if not phone:
                conv_details = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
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
                await chatwoot_service.resolve_other_conversations_for_phone(
                    phone_number=phone,
                    keep_conversation_id=conversation_id,
                    account_id=account_id
                )

            return True
        except Exception as e:
            logger.error(f"[LIFECYCLE] Erro ao abrir/rotular conversa #{conversation_id} na Conta {account_id}: {e}")
            return False

    async def travar_bot_conta_principal(
        self,
        phone_number: str,
        customer_name: Optional[str] = None,
        agent_email: Optional[str] = None,
        agent_id: Optional[int] = None
    ) -> Optional[int]:
        """
        Garante que a conversa correspondente na Conta 1 (Principal) esteja ABERTA com etiquetas
        proativo/sistema e agente atribuído, desativando o Agent Bot (Typebot) no Chatwoot.
        """
        return await chatwoot_service.ensure_main_account_bot_lock(
            phone_number=phone_number,
            customer_name=customer_name,
            agent_email=agent_email,
            agent_id=agent_id
        )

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
        finally:
            chatwoot_service.limpar_ativo_departamento(phone_number)
        return resolved_any

    async def executar_limpeza_conversas_expiradas(self, max_idle_hours: int = 24) -> dict:
        """
        Varre todas as contas do Chatwoot (Principal e Departamentos) e encerra automaticamente
        as conversas que estejam fora da janela de 24h ou sem atividade dentro do período estipulado.
        """
        import time
        from datetime import datetime, timezone

        contas = list(set([settings.CHATWOOT_ACCOUNT_ID] + list(settings.CHATWOOT_AREA_ACCOUNTS.values())))
        total_resolvidas = 0
        detalhes_por_conta = {}
        agora_ts = time.time()
        limite_segundos = max_idle_hours * 3600

        for acc_id in contas:
            acc_resolvidas = 0
            seen_conv_ids = set()

            for st_param in ("open", "pending"):
                try:
                    resp = await chatwoot_service._request("GET", f"conversations?status={st_param}", account_id=acc_id)
                    payload_convs = extract_conversations_payload(resp) if resp else []

                    if payload_convs and isinstance(payload_convs, list):
                        for conv in payload_convs:
                            if not isinstance(conv, dict):
                                continue
                            conv_id = conv.get("id")
                            if not conv_id or conv_id in seen_conv_ids:
                                continue
                            seen_conv_ids.add(conv_id)

                            can_reply = conv.get("can_reply", True)
                            last_activity = conv.get("last_activity_at") or conv.get("timestamp") or 0

                            is_expired = (can_reply is False)
                            if not is_expired and last_activity > 0:
                                is_expired = (agora_ts - last_activity) > limite_segundos

                            if is_expired:
                                res_status = await chatwoot_service.toggle_conversation_status(conv_id, status="resolved", account_id=acc_id)
                                if res_status:
                                    await chatwoot_service.add_conversation_labels(conv_id, [], account_id=acc_id)
                                    acc_resolvidas += 1
                                    total_resolvidas += 1
                                    logger.info(f"[AUTO-RESOLVE] Conversa #{conv_id} da Conta {acc_id} encerrada por expiração de janela (> {max_idle_hours}h).")
                except Exception as e:
                    logger.error(f"[AUTO-RESOLVE ERRO] Falha ao processar conta {acc_id} ({st_param}): {e}")

            detalhes_por_conta[str(acc_id)] = acc_resolvidas

        return {
            "status": "success",
            "total_encerradas": total_resolvidas,
            "detalhes_por_conta": detalhes_por_conta,
            "max_idle_hours": max_idle_hours
        }


lifecycle_service = ConversationLifecycleService()
