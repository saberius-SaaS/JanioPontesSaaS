from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.core.chatwoot_service import chatwoot_service, extract_phone_from_conversation
from app.core.config import settings
from .schemas import ResponderRequest
from .helpers import _obter_usuario_atual, _validar_permissao_conta

router = APIRouter()


@router.get("/conversas/{account_id}/{conversation_id}/mensagens")
async def obter_mensagens_conversa(account_id: int, conversation_id: int, request: Request, db: Session = Depends(get_db)):
    """
    Retorna o histórico detalhado de mensagens de uma conversa específica após validar a permissão de área do usuário.
    """
    user = _obter_usuario_atual(request, db)
    _validar_permissao_conta(user, account_id, db)
    # Libera imediatamente a conexão do PostgreSQL antes de buscar mensagens no Chatwoot
    db.close()

    resp = await chatwoot_service.get_conversation_messages(conversation_id, account_id=account_id)
    if not resp:
        return {"status": "success", "payload": []}
        
    messages_list = resp if isinstance(resp, list) else resp.get("payload", [])
    
    formatted_messages = []
    chatwoot_base = settings.CHATWOOT_BASE_URL.rstrip("/")
    import re

    if isinstance(messages_list, list):
        for msg in sorted(messages_list, key=lambda m: m.get("id", 0)):
            sender_info = msg.get("sender") or {}
            sender_type = msg.get("sender_type") or ("User" if msg.get("message_type") == 1 else "Contact")
            content_attrs = msg.get("content_attributes") or {}
            custom_sender_name = content_attrs.get("sender_name")
            
            raw_attachments = msg.get("attachments") or []
            formatted_attachments = []
            for att in raw_attachments:
                if not isinstance(att, dict):
                    continue
                file_url = att.get("data_url") or att.get("thumb_url") or att.get("file_url") or att.get("url") or ""
                if file_url:
                    if file_url.startswith("/"):
                        file_url = f"{chatwoot_base}{file_url}"
                    elif "chatwoot-server-us" in file_url or "localhost" in file_url or "127.0.0.1" in file_url:
                        file_url = re.sub(r"https?://[^/]+", chatwoot_base, file_url)
                    elif file_url.startswith("http://"):
                        file_url = file_url.replace("http://", "https://", 1)

                file_type = (att.get("file_type") or "").lower()
                content_type = (att.get("content_type") or "").lower()
                ext = (att.get("extension") or "").lower()

                if not file_type or file_type in ("file", "fallback", "location"):
                    if ext in ("png", "jpg", "jpeg", "gif", "webp", "bmp", "svg") or "image" in content_type or re.search(r"\.(png|jpe?g|gif|webp|bmp|svg)", file_url, re.I):
                        file_type = "image"
                    elif ext in ("mp3", "ogg", "wav", "m4a") or "audio" in content_type or re.search(r"\.(mp3|ogg|wav|m4a)", file_url, re.I):
                        file_type = "audio"
                    elif ext in ("mp4", "webm", "mov") or "video" in content_type or re.search(r"\.(mp4|webm|mov)", file_url, re.I):
                        file_type = "video"

                formatted_attachments.append({
                    "id": att.get("id"),
                    "file_type": file_type,
                    "data_url": file_url,
                    "thumb_url": file_url,
                    "file_size": att.get("file_size"),
                    "extension": ext
                })

            # Se houver URLs de arquivos no texto da mensagem, extrair para formatted_attachments se não estiverem presentes
            msg_text = msg.get("content") or ""
            existing_urls = {a.get("data_url") for a in formatted_attachments if a.get("data_url")}
            found_urls = re.findall(r"https?://[^\s<>\"']+", msg_text)

            for raw_url in found_urls:
                clean_url = raw_url.rstrip(".,;!)]")
                if clean_url not in existing_urls:
                    if clean_url.startswith("http://"):
                        clean_url = clean_url.replace("http://", "https://", 1)
                    if "chatwoot-server-us" in clean_url or "localhost" in clean_url or "127.0.0.1" in clean_url:
                        clean_url = re.sub(r"https?://[^/]+", chatwoot_base, clean_url)
                        
                    ext_match = re.search(r"\.([a-z0-9]{3,4})(\?.*)?$", clean_url, re.I)
                    ext_str = ext_match.group(1).lower() if ext_match else ""
                    
                    f_type = "file"
                    if ext_str in ("png", "jpg", "jpeg", "gif", "webp", "bmp", "svg") or re.search(r"\.(png|jpe?g|gif|webp|bmp|svg)", clean_url, re.I) or "active_storage" in clean_url or "uploads" in clean_url:
                        f_type = "image"
                    elif ext_str in ("mp3", "ogg", "wav", "m4a") or re.search(r"\.(mp3|ogg|wav|m4a)", clean_url, re.I):
                        f_type = "audio"
                    elif ext_str in ("mp4", "webm", "mov") or re.search(r"\.(mp4|webm|mov)", clean_url, re.I):
                        f_type = "video"
                        
                    formatted_attachments.append({
                        "id": None,
                        "file_type": f_type,
                        "data_url": clean_url,
                        "thumb_url": clean_url,
                        "file_size": None,
                        "extension": ext_str
                    })
                    existing_urls.add(clean_url)
            
            formatted_messages.append({
                "id": msg.get("id"),
                "content": msg.get("content") or "",
                "message_type": msg.get("message_type"),  # 0=incoming, 1=outgoing, 2=activity, 3=template
                "private": msg.get("private", False),
                "created_at": msg.get("created_at"),
                "status": msg.get("status"),
                "content_attributes": content_attrs,
                "attachments": formatted_attachments,
                "sender": {
                    "id": sender_info.get("id"),
                    "name": custom_sender_name or sender_info.get("name") or ("Atendente" if msg.get("message_type") == 1 else "Cliente"),
                    "avatar": sender_info.get("avatar_url") or sender_info.get("thumbnail") or "",
                    "type": sender_type
                }
            })

    return {"status": "success", "payload": formatted_messages}


@router.post("/conversas/{account_id}/{conversation_id}/responder")
async def responder_conversa(account_id: int, conversation_id: int, request: Request, db: Session = Depends(get_db)):
    """
    Envia uma mensagem pública (WhatsApp) ou Nota Privada interna vinculando ao atendente logado no SaaS,
    suportando envio de texto e/ou múltiplos arquivos/imagens anexados.
    """
    content_type = request.headers.get("content-type", "")
    content = ""
    is_private = False
    files_payload = []

    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        content = str(form.get("content") or "").strip()
        is_private_raw = form.get("is_private") or form.get("private")
        is_private = str(is_private_raw).lower() in ("true", "1", "yes", "on")

        for key, value in form.multi_items():
            if key in ("files", "files[]", "attachments", "attachments[]") and hasattr(value, "filename") and value.filename:
                file_bytes = await value.read()
                mime = value.content_type or "application/octet-stream"
                files_payload.append((value.filename, file_bytes, mime))
    else:
        try:
            payload = await request.json()
            content = str(payload.get("content") or "").strip()
            is_private = bool(payload.get("is_private", False))
        except Exception:
            raise HTTPException(status_code=400, detail="Formato de requisição inválido")

    user = _obter_usuario_atual(request, db)
    _validar_permissao_conta(user, account_id, db)
    user_email = user.email if user else None
    user_nome = user.nome if user else None
    # Libera imediatamente a conexão do PostgreSQL antes de disparar o envio no Chatwoot
    db.close()

    if not content and not files_payload:
        raise HTTPException(status_code=400, detail="A mensagem deve conter texto ou pelo menos um arquivo/imagem anexado")

    agent_id = await chatwoot_service.get_agent_by_email(
        email=user_email,
        user_name=user_nome,
        account_id=account_id
    )

    sender_name = user_nome or "Atendente"

    result = await chatwoot_service.send_message_with_attachments(
        conversation_id=conversation_id,
        content=content,
        is_private=is_private,
        agent_id=agent_id,
        account_id=account_id,
        sender_name=sender_name,
        files=files_payload
    )

    if result and result.get("id"):
        if not is_private:
            await chatwoot_service.toggle_conversation_status(conversation_id, status="open", account_id=account_id)
            await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"], account_id=account_id)
            if agent_id:
                await chatwoot_service.assign_to_agent_id(conversation_id, agent_id, account_id=account_id)
            
            # Se a mensagem foi enviada em conta de departamento, garantir a trava do bot na Conta 1 (Principal)
            if account_id != settings.CHATWOOT_ACCOUNT_ID:
                try:
                    conv_info = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
                    if conv_info:
                        c_dict = conv_info.get("payload") if isinstance(conv_info, dict) and "payload" in conv_info else conv_info
                        phone_dest = extract_phone_from_conversation(c_dict)
                        if phone_dest:
                            await chatwoot_service.ensure_main_account_bot_lock(phone_dest)
                except Exception:
                    pass

        return {"status": "success", "message_id": result.get("id"), "private": is_private}
    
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
