from fastapi import APIRouter, Depends, Request, BackgroundTasks
from sqlalchemy.orm import Session
import logging

from app.database import get_db
from app.core.chatwoot_service import chatwoot_service

logger = logging.getLogger(__name__)
router = APIRouter()

async def processar_evento_chatwoot(payload: dict):
    """Processa o evento em background para liberar o webhook imediatamente"""
    event_type = payload.get("event")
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
    Recebe eventos em tempo real do Chatwoot (ex: mensagem recebida, contato criado).
    """
    payload = await request.json()
    
    # Executa de forma síncrona para evitar que o Agent Bot responda antes da mudança de status
    await processar_evento_chatwoot(payload)
            
    return {"status": "success"}
