import logging
import asyncio
from typing import Optional, List, Tuple, Dict, Any
from fastapi import HTTPException

from app.core.config import settings
from app.core.chatwoot_service import (
    chatwoot_service,
    extract_phone_from_conversation,
    extract_phone_from_contact_info
)
from app.models.usuario import Usuario
from .lifecycle import lifecycle_service
from .helpers import _calcular_can_reply_conversa, formatar_mensagem_com_atendente

logger = logging.getLogger(__name__)


class MessagingService:
    """
    Serviço para envio de mensagens públicas, notas privadas e arquivos/anexos
    através da Central de Atendimento.
    """

    async def enviar_mensagem_central(
        self,
        conversation_id: int,
        account_id: int,
        user: Optional[Usuario],
        content: str = "",
        is_private: bool = False,
        files_payload: Optional[List[Tuple[str, bytes, str]]] = None
    ) -> Dict[str, Any]:
        """
        Envia mensagem pública ou nota privada no Chatwoot, com suporte a múltiplos anexos,
        garantindo status 'open' e trava anti-Typebot na Conta 1.
        """
        if not content and not files_payload:
            raise HTTPException(status_code=400, detail="A mensagem deve conter texto ou pelo menos um arquivo/imagem anexado.")

        if not is_private:
            # Valida se a janela de 24 horas da Meta para WhatsApp está aberta
            msgs_resp = await chatwoot_service.get_conversation_messages(conversation_id, account_id=account_id)
            msgs_list = msgs_resp if isinstance(msgs_resp, list) else (msgs_resp.get("payload") if isinstance(msgs_resp, dict) else [])
            if not _calcular_can_reply_conversa(messages=msgs_list):
                raise HTTPException(
                    status_code=400,
                    detail="A janela de 24 horas do WhatsApp está fechada para este cliente. Envie um Modelo/Template Meta oficial para abrir a conversa antes de enviar mensagens comuns."
                )

        user_email = user.email if user else None
        user_nome = user.nome if user else "Atendente"

        agent_id = await chatwoot_service.get_agent_by_email(
            email=user_email,
            user_name=user_nome,
            account_id=account_id
        )

        content_para_envio = content
        if not is_private and content:
            content_para_envio = formatar_mensagem_com_atendente(
                content=content,
                user=user,
                account_id=account_id
            )

        if files_payload and len(files_payload) > 1 and not is_private:
            # A API da Meta Cloud WhatsApp exige 1 arquivo por payload HTTP. Para garantir que o cliente
            # receba 100% dos arquivos no WhatsApp, despachamos o primeiro arquivo acompanhado do texto
            # e os arquivos adicionais em mensagens sequenciais individuais imediatas.
            first_file = [files_payload[0]]
            result = await chatwoot_service.send_message_with_attachments(
                conversation_id=conversation_id,
                content=content_para_envio,
                is_private=is_private,
                agent_id=agent_id,
                account_id=account_id,
                sender_name=user_nome,
                files=first_file
            )

            for extra_file in files_payload[1:]:
                try:
                    await asyncio.sleep(0.3)
                    await chatwoot_service.send_message_with_attachments(
                        conversation_id=conversation_id,
                        content="",
                        is_private=is_private,
                        agent_id=agent_id,
                        account_id=account_id,
                        sender_name=user_nome,
                        files=[extra_file]
                    )
                except Exception as e:
                    logger.warning(f"[MESSAGING] Erro ao despachar anexo sequencial #{extra_file[0]}: {e}")
        else:
            result = await chatwoot_service.send_message_with_attachments(
                conversation_id=conversation_id,
                content=content_para_envio,
                is_private=is_private,
                agent_id=agent_id,
                account_id=account_id,
                sender_name=user_nome,
                files=files_payload
            )

        if not result or not result.get("id"):
            raise HTTPException(
                status_code=503,
                detail="Serviço de atendimento temporariamente indisponível. Por favor, tente novamente em instantes."
            )

        # Se for mensagem pública, manter conversa aberta e travar o Typebot na Conta 1
        if not is_private:
            await chatwoot_service.toggle_conversation_status(conversation_id, status="open", account_id=account_id)
            await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"], account_id=account_id)

            try:
                conv_info = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
                c_dict = conv_info.get("payload") if isinstance(conv_info, dict) and "payload" in conv_info else (conv_info if isinstance(conv_info, dict) else {})
                
                # Se a conversa estiver desatribuída ou atribuída ao Sistema SaaS (ID 12 / tecnologia@janiopontes.com.br),
                # atribui para o primeiro operador humano que responder
                curr_assignee = (c_dict.get("meta", {}).get("assignee", {}).get("id") or 
                                 c_dict.get("assignee_id"))
                curr_assignee_email = (c_dict.get("meta", {}).get("assignee", {}).get("email") or "").strip().lower()
                
                if agent_id and (not curr_assignee or curr_assignee == 12 or curr_assignee_email == "tecnologia@janiopontes.com.br"):
                    await chatwoot_service.assign_to_agent_id(conversation_id, agent_id, account_id=account_id)

                phone_dest = extract_phone_from_conversation(c_dict)
                if not phone_dest:
                    c_id = (c_dict.get("meta", {}).get("sender", {}).get("id") or 
                            c_dict.get("contact_inbox", {}).get("contact_id") or 
                            c_dict.get("contact", {}).get("id"))
                    if c_id:
                        c_info = await chatwoot_service._request("GET", f"contacts/{c_id}", account_id=account_id)
                        if c_info:
                            phone_dest = extract_phone_from_contact_info(c_info)

                if phone_dest:
                    agent_id_conta1 = await chatwoot_service.get_agent_by_email(
                        email=user_email,
                        user_name=user_nome,
                        account_id=settings.CHATWOOT_ACCOUNT_ID
                    )
                    await lifecycle_service.travar_bot_conta_principal(
                        phone_dest,
                        agent_id=agent_id_conta1,
                        agent_email=user_email
                    )
            except Exception as e:
                logger.warning(f"[MESSAGING] Falha ao sincronizar trava na Conta 1: {e}")


        return {
            "status": "success",
            "message_id": result.get("id"),
            "private": is_private
        }


messaging_service = MessagingService()
