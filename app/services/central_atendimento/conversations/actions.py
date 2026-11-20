import logging
from typing import Optional, Any

from app.core.config import settings
from app.core.chatwoot_service import (
    chatwoot_service,
    extract_phone_from_conversation,
    extract_phone_from_contact_info
)
from app.services.central_atendimento.lifecycle import lifecycle_service
from app.services.central_atendimento.command_service import command_service
from app.services.central_atendimento.helpers import formatar_mensagem_com_atendente
from ._common import _CONVERSAS_CACHE, MENSAGEM_PADRAO_ENCERRAMENTO

logger = logging.getLogger(__name__)


async def listar_agentes_da_conta(account_id: int) -> list[dict]:
    """Retorna lista de agentes formatada da conta no Chatwoot."""
    res = await chatwoot_service._request("GET", "agents", account_id=account_id)
    if not res:
        return []

    agents_raw = res.get("payload", res) if isinstance(res, dict) else res
    if not isinstance(agents_raw, list):
        return []

    return [
        {
            "id": a.get("id"),
            "name": a.get("name") or a.get("email") or "Agente",
            "email": a.get("email") or "",
            "role": a.get("role") or "agent"
        }
        for a in agents_raw if isinstance(a, dict)
    ]


async def atribuir_agente(account_id: int, conversation_id: int, agent_id: Optional[int]) -> bool:
    """Atribui ou reatribui a conversa a um agente."""
    sucesso = await chatwoot_service.assign_to_agent_id(conversation_id, agent_id, account_id=account_id)
    if sucesso:
        _CONVERSAS_CACHE.clear()
    return bool(sucesso)


async def alterar_status(
    account_id: int,
    conversation_id: int,
    status: str,
    enviar_mensagem_encerramento: bool,
    user: Any
) -> bool:
    """Altera o status da conversa com envio opcional de mensagem padrão e sincronização."""
    user_email = user.email if user else None
    user_nome = user.nome if user else "Atendente"

    if status == "resolved" and enviar_mensagem_encerramento:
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

    sucesso = await chatwoot_service.toggle_conversation_status(conversation_id, status=status, account_id=account_id)
    if sucesso:
        if status == "resolved":
            await chatwoot_service.add_conversation_labels(conversation_id, [], account_id=account_id)
            if account_id != settings.CHATWOOT_ACCOUNT_ID:
                conv_details = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
                if conv_details:
                    c_dict = conv_details.get("payload") if isinstance(conv_details, dict) and "payload" in conv_details else conv_details
                    phone = extract_phone_from_conversation(c_dict)
                    if phone:
                        await lifecycle_service.sincronizar_encerramento_conta_principal(phone, origin_account_id=account_id)
        elif status == "open":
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
        return True
    return False


async def transferir_conversa(account_id: int, conversation_id: int, target_area: str) -> bool:
    """Transfere conversa via etiqueta para outro setor."""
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
        return True
    return False
