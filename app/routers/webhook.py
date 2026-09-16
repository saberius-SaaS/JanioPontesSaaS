from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
import logging

from app.database import get_db
from app.core.chatwoot_service import chatwoot_service

logger = logging.getLogger(__name__)
router = APIRouter()

from app.core.config import settings

async def processar_transferencia_entre_contas(payload: dict):
    """
    Detecta quando uma conversa recebe uma etiqueta 'transferir_[area]' e realiza
    a migração para a Conta do Chatwoot da área de destino.
    """
    event_type = payload.get("event")
    conversation = payload.get("conversation") or {}
    
    # Extrair etiquetas (podem vir no payload raiz ou dentro de conversation, e podem ser strings ou dicts)
    raw_labels = conversation.get("labels") or payload.get("labels") or payload.get("changed_attributes", [{}])[0].get("labels", {})
    
    # Se vier como dicionário {"previous_value": [...], "current_value": [...]}
    if isinstance(raw_labels, dict):
        raw_labels = raw_labels.get("current_value") or raw_labels.get("value") or []
        
    labels_list = []
    if isinstance(raw_labels, list):
        for item in raw_labels:
            if isinstance(item, str):
                labels_list.append(item)
            elif isinstance(item, dict) and "title" in item:
                labels_list.append(item.get("title"))
            elif isinstance(item, dict) and "name" in item:
                labels_list.append(item.get("name"))

    target_area = None
    for label in labels_list:
        if isinstance(label, str) and label.lower().startswith("transferir_"):
            target_area = label.lower().replace("transferir_", "").upper().strip()
            break
            
    if not target_area or target_area not in settings.CHATWOOT_AREA_ACCOUNTS:
        return

    logger.info(f"[TRANSFERÊNCIA WEBHOOK] Etiqueta de transferência detectada: 'transferir_{target_area.lower()}' (Evento: {event_type})")

    meta_account_id = settings.CHATWOOT_AREA_ACCOUNTS[target_area]
    meta_inbox_id = settings.CHATWOOT_AREA_INBOXES[target_area]
    current_account_id = payload.get("account", {}).get("id") or conversation.get("account_id")

    # Evita re-transferir se já estiver na conta de destino
    if current_account_id == meta_account_id:
        return

    # Tenta obter telefone da conversa ou do remetente
    sender = payload.get("sender") or conversation.get("meta", {}).get("sender") or {}
    phone_number = sender.get("phone_number") or conversation.get("meta", {}).get("sender", {}).get("phone_number")
    contact_name = sender.get("name") or "Cliente WhatsApp"
    contact_email = sender.get("email")

    if not phone_number:
        logger.warning(f"[TRANSFERÊNCIA AVISO] Impossível transferir conversa {conversation.get('id')}: telefone ausente.")
        return

    logger.info(f"[TRANSFERÊNCIA] Transferindo atendimento do telefone {phone_number} para a área {target_area} (Conta {meta_account_id})")

    # 1. Obter ou criar contato na nova conta
    new_contact_id = await chatwoot_service.get_or_create_contact(
        name=contact_name,
        email=contact_email,
        phone_number=phone_number,
        account_id=meta_account_id,
        inbox_id=meta_inbox_id
    )

    if new_contact_id:
        # 2. Criar nova conversa na conta de destino
        new_conv_id = await chatwoot_service.get_or_create_conversation(
            contact_id=new_contact_id,
            account_id=meta_account_id,
            inbox_id=meta_inbox_id
        )

        if new_conv_id:
            # 3. Adicionar mensagem de contexto interno informando a origem
            await chatwoot_service._request(
                method="POST",
                endpoint=f"conversations/{new_conv_id}/messages",
                data={
                    "content": f"🔄 [Atendimento Transferido] Conversa vinda da área anterior. Tag aplicada: transferir_{target_area.lower()}",
                    "message_type": "outgoing",
                    "private": True
                },
                account_id=meta_account_id
            )
            # 4. Resolver conversa antiga na conta de origem
            if current_account_id and conversation.get("id"):
                await chatwoot_service.toggle_conversation_status(conversation.get("id"), status="resolved", account_id=current_account_id)
                
            logger.info(f"[TRANSFERÊNCIA SUCESSO] Conversa {new_conv_id} aberta na Conta {meta_account_id} ({target_area})")


async def processar_evento_chatwoot(payload: dict):
    """Processa o evento em background para liberar o webhook imediatamente"""
    event_type = payload.get("event")
    
    # Verificação de transferência por etiquetas
    if event_type in ("conversation_updated", "message_created"):
        await processar_transferencia_entre_contas(payload)

    if event_type == "message_created":
        message_type = payload.get("message_type")
        content = payload.get("content")
        sender = payload.get("sender", {})
        conversation = payload.get("conversation", {})
        conversation_id = conversation.get("id")
        
        # 1. Tratar mensagens enviadas pelo próprio agente (proativas) antes do cliente responder
        if message_type in ("outgoing", "template") and conversation_id:
            assignee_id = conversation.get("assignee_id")
            sender_id = sender.get("id")
            
            # Verifica se quem enviou foi um User (agente do Chatwoot)
            is_user = sender.get("type") in ("user", "User")
            if not is_user and "email" in sender and "role" in sender:
                is_user = True
                
            if not assignee_id and is_user and sender_id:
                logger.info(f"[CHATWOOT PROATIVO] Agente {sender.get('name')} iniciou a conversa {conversation_id}. Atribuindo a ele preventivamente.")
                await chatwoot_service.assign_to_agent_id(conversation_id, sender_id)
                await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"])

        # 2. Lógica de fallback para quando o cliente responde
        if message_type == "incoming" and conversation_id:
            logger.info(f"[BACKGROUND] Processando mensagem de {sender.get('name')}: {content} na conversa {conversation_id}")
            
            # Buscar histórico para ver se foi ativa
            history = await chatwoot_service.get_conversation_messages(conversation_id)
            is_proactive = False
            
            if history:
                # O Chatwoot pode retornar a lista diretamente ou encapsulada
                messages_list = history if isinstance(history, list) else history.get("payload", [])
                if isinstance(messages_list, list) and messages_list:
                    # Ordenar por ID para pegar a primeira mensagem da história (mais antiga)
                    sorted_msgs = sorted(messages_list, key=lambda m: m.get("id", 0))
                    first_msg_type = sorted_msgs[0].get("message_type")
                    is_proactive = first_msg_type in ("outgoing", "template")
            
            if is_proactive:
                # Se ainda não estiver atribuída, atribui ao agente padrão
                if not conversation.get("assignee_id"):
                    logger.info(f"[CHATWOOT BYPASS] Conversa {conversation_id} foi iniciada por um agente. Atribuindo agente e marcando etiquetas para desativar bot.")
                    await chatwoot_service.assign_to_default_agent(conversation_id)
                    await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"])


@router.post("/chatwoot")
async def chatwoot_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Recebe eventos em tempo real do Chatwoot (ex: mensagem recebida, contato criado, etiquetas).
    """
    payload = await request.json()
    
    # Executa de forma síncrona para evitar que o Agent Bot responda antes da mudança de status
    await processar_evento_chatwoot(payload)
            
    return {"status": "success"}

