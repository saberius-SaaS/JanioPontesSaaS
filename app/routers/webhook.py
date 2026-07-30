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
        sender = payload.get("sender", {}).get("name")
        conversation = payload.get("conversation", {})
        conversation_id = conversation.get("id")
        
        # Ignorar mensagens enviadas pelo próprio agente
        if message_type == "incoming" and conversation_id:
            logger.info(f"[BACKGROUND] Processando mensagem de {sender}: {content} na conversa {conversation_id}")
            
            # Buscar histórico para ver se foi ativa
            history = await chatwoot_service.get_conversation_messages(conversation_id)
            is_proactive = False
            
            if history:
                # O Chatwoot pode retornar a lista diretamente ou encapsulada
                messages_list = history if isinstance(history, list) else history.get("payload", [])
                if isinstance(messages_list, list):
                    # Se há qualquer mensagem 'outgoing' (enviada pelo atendente/sistema) antes no chat
                    is_proactive = any(msg.get("message_type") == "outgoing" for msg in messages_list)
            
            if is_proactive:
                logger.info(f"[CHATWOOT BYPASS] Conversa {conversation_id} foi iniciada por um agente. Forçando status 'open' para desativar bot.")
                # Mudar status para 'open' remove o controle do Agent Bot e notifica a equipe
                await chatwoot_service.toggle_conversation_status(conversation_id, "open")

@router.post("/chatwoot")
async def chatwoot_webhook(request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    Recebe eventos em tempo real do Chatwoot (ex: mensagem recebida, contato criado).
    """
    payload = await request.json()
    
    # Adiciona a rotina na fila de execução em segundo plano
    background_tasks.add_task(processar_evento_chatwoot, payload)
            
    return {"status": "success"}
