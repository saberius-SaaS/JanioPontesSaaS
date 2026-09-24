from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.core.chatwoot_service import chatwoot_service
from .schemas import ResponderRequest
from .helpers import _obter_usuario_atual

router = APIRouter()


@router.get("/conversas/{account_id}/{conversation_id}/mensagens")
async def obter_mensagens_conversa(account_id: int, conversation_id: int):
    """
    Retorna o histórico detalhado de mensagens de uma conversa específica.
    """
    resp = await chatwoot_service.get_conversation_messages(conversation_id, account_id=account_id)
    if not resp:
        return {"status": "success", "payload": []}
        
    messages_list = resp if isinstance(resp, list) else resp.get("payload", [])
    
    formatted_messages = []
    if isinstance(messages_list, list):
        for msg in sorted(messages_list, key=lambda m: m.get("id", 0)):
            sender_info = msg.get("sender") or {}
            sender_type = msg.get("sender_type") or ("User" if msg.get("message_type") == 1 else "Contact")
            content_attrs = msg.get("content_attributes") or {}
            custom_sender_name = content_attrs.get("sender_name")
            
            formatted_messages.append({
                "id": msg.get("id"),
                "content": msg.get("content") or "",
                "message_type": msg.get("message_type"),  # 0=incoming, 1=outgoing, 2=activity, 3=template
                "private": msg.get("private", False),
                "created_at": msg.get("created_at"),
                "status": msg.get("status"),
                "content_attributes": content_attrs,
                "sender": {
                    "id": sender_info.get("id"),
                    "name": custom_sender_name or sender_info.get("name") or ("Atendente" if msg.get("message_type") == 1 else "Cliente"),
                    "avatar": sender_info.get("avatar_url") or sender_info.get("thumbnail") or "",
                    "type": sender_type
                }
            })

    return {"status": "success", "payload": formatted_messages}


@router.post("/conversas/{account_id}/{conversation_id}/responder")
async def responder_conversa(account_id: int, conversation_id: int, payload: ResponderRequest, request: Request, db: Session = Depends(get_db)):
    """
    Envia uma mensagem pública (WhatsApp) ou Nota Privada interna vinculando ao atendente logado no SaaS.
    """
    if not payload.content or not payload.content.strip():
        raise HTTPException(status_code=400, detail="Conteúdo da mensagem não pode ser vazio")

    user = _obter_usuario_atual(request, db)
    agent_id = await chatwoot_service.get_agent_by_email(
        email=user.email if user else None,
        user_name=user.nome if user else None,
        account_id=account_id
    )

    msg_data = {
        "content": payload.content.strip(),
        "message_type": "outgoing",
        "private": payload.is_private,
        "content_attributes": {
            "sender_name": user.nome if user else "Atendente"
        }
    }
    if agent_id:
        msg_data["user_id"] = agent_id

    result = await chatwoot_service._request(
        method="POST",
        endpoint=f"conversations/{conversation_id}/messages",
        data=msg_data,
        account_id=account_id
    )

    if result and result.get("id"):
        if not payload.is_private and agent_id:
            await chatwoot_service.assign_to_agent_id(conversation_id, agent_id, account_id=account_id)
        return {"status": "success", "message_id": result.get("id"), "private": payload.is_private}
    
    raise HTTPException(status_code=500, detail="Falha ao enviar mensagem no Chatwoot")


@router.get("/templates/{account_id}")
async def listar_templates_meta(account_id: str):
    """
    Retorna os templates/modelos oficiais APROVADOS no Meta WhatsApp Cloud API para a empresa.
    """
    templates_oficiais = [
        {
            "name": "primeiro_contato",
            "label": "👋 Primeiro Contato / Atualização de Cadastro",
            "category": "UTILITY",
            "language": "pt_BR",
            "body": "Olá, {{1}}! Tudo bem? Aqui é da Janio Pontes Contabilidade. Estamos atualizando nosso WhatsApp para facilitar o atendimento e o envio de documentos. Por favor, responda com um 'OK' para confirmarmos este número como seu canal oficial de suporte."
        }
    ]
    return {"status": "success", "templates": templates_oficiais}
