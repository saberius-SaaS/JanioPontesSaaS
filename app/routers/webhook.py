from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from typing import Optional
import logging

from app.database import get_db
from app.core.config import settings
from app.services.central_atendimento.relay_service import relay_service
from app.services.central_atendimento.command_service import command_service
from app.services.central_atendimento.lifecycle import lifecycle_service
from app.core.chatwoot_service import (
    chatwoot_service,
    _phones_match,
    extract_conversations_payload,
    extract_phone_from_contact_info,
    extract_phone_from_conversation
)

logger = logging.getLogger(__name__)
router = APIRouter()


async def processar_evento_chatwoot(payload: dict, db: Optional[Session] = None):
    """
    Processa eventos do webhook do Chatwoot delegando para os serviços especializados:
    - Sincronização de contatos (RelayService)
    - Transferências por etiquetas e atalhos de atendente (CommandService)
    - Sincronização de encerramento de conversas (LifecycleService)
    - Roteamento e injeção Meta de mensagens recebidas (RelayService)
    """
    event_type = payload.get("event")

    # 0. Registro contínuo de dados de contato e conversa no cache em memória
    conversation = payload.get("conversation", {})
    sender = payload.get("sender") or conversation.get("meta", {}).get("sender", {})
    phone = extract_phone_from_conversation(conversation) or (extract_phone_from_contact_info(sender) if isinstance(sender, dict) else None)
    conv_id = conversation.get("id")
    acc_id = payload.get("account", {}).get("id") or conversation.get("account_id")
    if phone:
        data_entry = {
            "conversation_id": conv_id,
            "account_id": acc_id,
            "phone_number": phone,
            "name": (sender.get("name") if isinstance(sender, dict) else None) or "Cliente WhatsApp"
        }
        if conv_id:
            chatwoot_service.registrar_conversa_cache(conv_id, data_entry)
        if acc_id == 1:
            chatwoot_service.registrar_ultima_conta_1(data_entry)

    # 1. Sincronização de contatos
    if event_type in ("contact_created", "contact_updated"):
        await relay_service.sincronizar_contato_entre_contas(payload)

    # 2. Transferências departamentais por etiquetas
    if event_type in ("conversation_updated", "conversation_status_changed", "message_created"):
        await command_service.processar_transferencia_por_etiqueta(payload)

        # Sincronização de encerramento
        conversation = payload.get("conversation", {})
        new_status = conversation.get("status") or payload.get("status")
        if new_status == "resolved":
            account_id = payload.get("account", {}).get("id") or conversation.get("account_id")
            meta_sender = conversation.get("meta", {}).get("sender", {})
            phone = meta_sender.get("phone_number")
            if phone and account_id:
                await lifecycle_service.sincronizar_encerramento_conta_principal(phone, origin_account_id=account_id)

    # 3. Processamento de mensagens criadas ou atualizadas (ex: anexo concluído por download assíncrono)
    if event_type in ("message_created", "message_updated"):
        # Invalida o cache da conversa para garantir que leituras na Central reflitam a nova mensagem sem delay
        conv_obj = payload.get("conversation") or {}
        c_id = conv_obj.get("id") or payload.get("conversation_id")
        a_id = payload.get("account", {}).get("id") or conv_obj.get("account_id")
        if c_id and a_id:
            try:
                from app.routers.central_atendimento.messages import invalidar_cache_mensagens
                invalidar_cache_mensagens(a_id, c_id)
            except Exception:
                pass

        message_type = payload.get("message_type")

        # Mensagens enviadas por atendentes (outgoing/template) apenas na criação
        if event_type == "message_created" and message_type in ("outgoing", "template"):
            # Verificar se é comando de atalho (#f, #p, etc.)
            executou_atalho = await command_service.verificar_e_executar_atalho_chat(payload)
            if not executou_atalho:
                content = (payload.get("content") or "").strip().lower()
                conversation = payload.get("conversation") or {}
                conv_status = conversation.get("status")

                # Se for mensagem de encerramento, transferência ou a conversa estiver resolvida, NÃO reabrir
                if "concluído" in content or "finalizado" in content or "transferindo" in content or "transferir" in content or conv_status == "resolved":
                    logger.info(f"[WEBHOOK] Mensagem outgoing de encerramento/transferência ou conversa #{conversation.get('id')} resolvida. Ignorando reabertura automática.")
                    return

                conversation_id = conversation.get("id")
                account_id = payload.get("account", {}).get("id") or conversation.get("account_id")
                if conversation_id and account_id:
                    sender = payload.get("sender") or {}
                    sender_id = sender.get("id")
                    sender_email = (sender.get("email") or "").strip().lower()
                    sender_name = (sender.get("name") or "").strip().lower()
                    is_user = sender.get("type") in ("user", "User") if isinstance(sender, dict) else False
                    is_service_bot = (sender_id == 12 or sender_email == "tecnologia@janiopontes.com.br" or "sistema saas" in sender_name)

                    if is_service_bot:
                        # Se for na Conta 1 (triagem do bot), NÃO marcar como open/sistema/proativo para não matar o fluxo do Typebot
                        if int(account_id) == settings.CHATWOOT_ACCOUNT_ID:
                            logger.info(f"[WEBHOOK] Mensagem do bot na Conta 1 (Triagem). Preservando fluxo do Typebot sem travar.")
                            return

                        # Mensagem originada do SaaS via API de serviço em departamentos: apenas garante status open e etiquetas de controle sem alterar atribuição
                        await chatwoot_service.toggle_conversation_status(conversation_id, status="open", account_id=account_id)
                        await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"], account_id=account_id)
                    else:
                        await lifecycle_service.garantir_conversa_aberta(
                            conversation_id=conversation_id,
                            account_id=account_id,
                            agent_id=sender_id if is_user else None
                        )

        # Mensagens recebidas de clientes (incoming)
        elif message_type == "incoming":
            if db is not None:
                await relay_service.processar_mensagem_incoming(payload, db=db)
            else:
                await relay_service.processar_mensagem_incoming(payload)


@router.post("/chatwoot")
async def chatwoot_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Endpoint de Webhook em tempo real do Chatwoot.
    """
    import hmac
    import hashlib
    import os

    raw_body = await request.body()
    wh_secret = os.getenv("CHATWOOT_WEBHOOK_SECRET", "").strip()
    sig_header = request.headers.get("X-Chatwoot-Signature", "").strip()
    if wh_secret:
        expected_sig = hmac.new(wh_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if not sig_header or not hmac.compare_digest(sig_header.replace("sha256=", ""), expected_sig):
            logger.warning("[WEBHOOK][SEC-006][LOG-ONLY] Assinatura X-Chatwoot-Signature ausente ou inválida.")
    else:
        logger.debug("[WEBHOOK][SEC-006][LOG-ONLY] CHATWOOT_WEBHOOK_SECRET não configurado.")

    payload = await request.json()

    event_type = payload.get("event")
    conv = payload.get("conversation", {})
    logger.warning(
        f"[WEBHOOK] event={event_type} | conv_id={conv.get('id')} | "
        f"account_id={payload.get('account', {}).get('id')} | labels={conv.get('labels')}"
    )

    await processar_evento_chatwoot(payload, db=db)

    return {"status": "success"}
