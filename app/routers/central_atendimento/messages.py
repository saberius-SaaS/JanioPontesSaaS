from fastapi import APIRouter, Depends, HTTPException, Request, BackgroundTasks
from starlette.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
import logging
import re
import time
import asyncio

from app.database import get_db
from app.core.chatwoot_service import (
    chatwoot_service,
    extract_phone_from_conversation,
    extract_phone_from_contact_info
)
from app.core.config import settings
from app.services.central_atendimento.messaging_service import messaging_service
from app.services.central_atendimento.lifecycle import lifecycle_service
from .schemas import ResponderRequest, EnviarTemplateConversaRequest
from .helpers import (
    _obter_usuario_atual,
    _validar_permissao_conta,
    _calcular_can_reply_conversa,
    remover_cabecalho_atendente
)

logger = logging.getLogger(__name__)
router = APIRouter()


# Cache em memória do último histórico válido por (account_id, conversation_id)
# Evita telas em branco ou "Nenhuma mensagem registrada" durante oscilações transitórias do Chatwoot
_MESSAGES_CACHE: dict[tuple[int, int], tuple[float, list, bool]] = {}


def invalidar_cache_mensagens(account_id: int | str, conversation_id: int | str) -> None:
    """Remove a conversa do cache de mensagens para que a próxima consulta recarregue do Chatwoot imediatamente."""
    try:
        _MESSAGES_CACHE.pop((int(account_id), int(conversation_id)), None)
    except Exception:
        pass


AUDIO_EXTENSIONS = ("mp3", "ogg", "oga", "opus", "m4a", "aac", "wav", "amr", "weba", "flac", "wma", "caf")
IMAGE_EXTENSIONS = ("png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "ico", "tiff")
VIDEO_EXTENSIONS = ("mp4", "webm", "mov", "avi", "mkv", "3gp")


@router.get("/conversas/{account_id}/{conversation_id}/mensagens")
async def obter_mensagens_conversa(
    account_id: int,
    conversation_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Retorna o histórico detalhado de mensagens de uma conversa específica após validar a permissão de área do usuário.
    """
    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    await run_in_threadpool(_validar_permissao_conta, user, account_id, db)
    # Libera imediatamente a conexão do PostgreSQL antes de buscar mensagens no Chatwoot
    db.close()
    # Marca a conversa como visualizada/lida no Chatwoot em background para não bloquear o carregamento das mensagens
    background_tasks.add_task(chatwoot_service.mark_conversation_as_read, conversation_id, account_id=account_id)

    now = time.time()
    cached = _MESSAGES_CACHE.get((account_id, conversation_id))
    # Cache curto de alta performance (4s): responde instantaneamente em 0.001s e poupa threads do Chatwoot
    if cached:
        cached_time, cached_msgs, cached_can_reply = cached
        if now - cached_time < 4.0 and cached_msgs:
            return {"status": "success", "payload": cached_msgs, "can_reply": cached_can_reply}

    try:
        resp = await asyncio.wait_for(
            chatwoot_service.get_conversation_messages(conversation_id, account_id=account_id),
            timeout=12.0
        )
    except asyncio.TimeoutError:
        logger.warning(
            f"[CENTRAL] Timeout de 12s ao buscar mensagens da conversa {conversation_id} (acc {account_id})"
        )
        if cached:
            _, cached_msgs, cached_can_reply = cached
            return {"status": "success", "payload": cached_msgs, "can_reply": cached_can_reply}
        return {"status": "error", "message": "Tempo limite excedido ao consultar mensagens. Tente novamente.", "payload": []}
    except Exception as e:
        logger.error(f"[CENTRAL] Erro ao buscar mensagens ({conversation_id}): {e}")
        if cached:
            _, cached_msgs, cached_can_reply = cached
            return {"status": "success", "payload": cached_msgs, "can_reply": cached_can_reply}
        return {"status": "error", "message": "Falha temporária ao carregar mensagens do Chatwoot", "payload": []}

    if not resp:
        if cached:
            _, cached_msgs, cached_can_reply = cached
            return {"status": "success", "payload": cached_msgs, "can_reply": cached_can_reply}
        return {"status": "error", "message": "Falha temporária ao carregar mensagens do Chatwoot", "payload": []}
        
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

                if file_type in ("voice", "voice_note", "audio_file") or file_type.startswith("audio"):
                    file_type = "audio"
                elif file_type.startswith("image"):
                    file_type = "image"
                elif file_type.startswith("video"):
                    file_type = "video"

                if not ext and file_url:
                    ext_match = re.search(r"\.([a-z0-9]{3,4})(?:\?.*)?$", file_url, re.I)
                    if ext_match:
                        ext = ext_match.group(1).lower()

                if not file_type or file_type in ("file", "fallback", "location"):
                    if ext in AUDIO_EXTENSIONS or "audio" in content_type or "opus" in content_type or re.search(r"\.(mp3|ogg|oga|opus|m4a|aac|wav|amr|weba|flac|wma|caf)(?:\?.*)?$", file_url, re.I):
                        file_type = "audio"
                    elif ext in IMAGE_EXTENSIONS or "image" in content_type or re.search(r"\.(png|jpe?g|gif|webp|bmp|svg|ico)(?:\?.*)?$", file_url, re.I):
                        file_type = "image"
                    elif ext in VIDEO_EXTENSIONS or "video" in content_type or re.search(r"\.(mp4|webm|mov|avi|3gp)(?:\?.*)?$", file_url, re.I):
                        file_type = "video"

                raw_filename = att.get("data_filename") or att.get("filename") or att.get("file_name") or ""
                if not raw_filename and file_url:
                    clean_path = file_url.split("?")[0].rstrip("/")
                    url_seg = clean_path.split("/")[-1]
                    if "." in url_seg and len(url_seg) < 150:
                        import urllib.parse
                        raw_filename = urllib.parse.unquote(url_seg)

                formatted_attachments.append({
                    "id": att.get("id"),
                    "file_type": file_type,
                    "data_url": file_url,
                    "thumb_url": file_url,
                    "file_size": att.get("file_size"),
                    "extension": ext,
                    "file_name": raw_filename or ""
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
                    if ext_str in AUDIO_EXTENSIONS or re.search(r"\.(mp3|ogg|oga|opus|m4a|aac|wav|amr|weba|flac|wma)(?:\?.*)?$", clean_url, re.I):
                        f_type = "audio"
                    elif ext_str in IMAGE_EXTENSIONS or re.search(r"\.(png|jpe?g|gif|webp|bmp|svg)(?:\?.*)?$", clean_url, re.I):
                        f_type = "image"
                    elif ext_str in VIDEO_EXTENSIONS or re.search(r"\.(mp4|webm|mov)(?:\?.*)?$", clean_url, re.I):
                        f_type = "video"
                    elif "active_storage" in clean_url or "uploads" in clean_url:
                        low_url = clean_url.lower()
                        if any(kw in low_url for kw in ("audio", "voice", "recording", "gravacao", "ptt")):
                            f_type = "audio"
                        elif any(kw in low_url for kw in ("foto", "image", "img", "picture", "photo")):
                            f_type = "image"
                        else:
                            f_type = "file"

                    inferred_name = ""
                    if clean_url:
                        clean_path = clean_url.split("?")[0].rstrip("/")
                        url_seg = clean_path.split("/")[-1]
                        if "." in url_seg and len(url_seg) < 150:
                            import urllib.parse
                            inferred_name = urllib.parse.unquote(url_seg)
                        
                    formatted_attachments.append({
                        "id": None,
                        "file_type": f_type,
                        "data_url": clean_url,
                        "thumb_url": clean_url,
                        "file_size": None,
                        "extension": ext_str,
                        "file_name": inferred_name or ""
                    })
                    existing_urls.add(clean_url)
            
            # Limpa o texto da mensagem quando há anexos extraídos para não duplicar texto de link com o card visual
            clean_content = msg_text
            if formatted_attachments:
                for raw_url in found_urls:
                    clean_content = clean_content.replace(raw_url, "")
                clean_content = re.sub(r"📎\s*\[(?:Arquivo\s*\/\s*Foto|Áudio|Audio|Anexo)\s*enviad[ao]\s*pelo\s*cliente\]:?", "", clean_content, flags=re.I)
                clean_content = re.sub(r"🔗\s*", "", clean_content)
                clean_content = re.sub(r"\[https?://[^\]]+\]\(https?://[^\)]+\)", "", clean_content)
                clean_content = re.sub(r"https?://[^\s<>\"']+", "", clean_content)
                clean_content = clean_content.strip()

            # Extrai e remove o cabeçalho (*Nome - Setor:*) para exibição limpa e sem duplicações no painel da Central
            header_match = re.match(r"^\s*\*([^\*\n]+) - ([^\*\n]+):\*\s*", clean_content)
            inferred_sender_name = None
            if header_match:
                inferred_sender_name = header_match.group(1).strip()
                clean_content = remover_cabecalho_atendente(clean_content)

            sender_display_name = custom_sender_name
            if not sender_display_name:
                raw_name = sender_info.get("name")
                if raw_name and raw_name != "Atendente":
                    sender_display_name = raw_name
                elif inferred_sender_name:
                    sender_display_name = inferred_sender_name
                elif raw_name:
                    sender_display_name = raw_name
                else:
                    sender_display_name = "Atendente" if msg.get("message_type") == 1 else "Cliente"

            formatted_messages.append({
                "id": msg.get("id"),
                "content": clean_content,
                "message_type": msg.get("message_type"),  # 0=incoming, 1=outgoing, 2=activity, 3=template
                "private": msg.get("private", False),
                "created_at": msg.get("created_at"),
                "status": msg.get("status"),
                "content_attributes": content_attrs,
                "attachments": formatted_attachments,
                "sender": {
                    "id": sender_info.get("id"),
                    "name": sender_display_name,
                    "avatar": sender_info.get("avatar_url") or sender_info.get("thumbnail") or "",
                    "type": sender_type
                }
            })


    can_reply_calc = _calcular_can_reply_conversa(messages=messages_list)

    if formatted_messages:
        _MESSAGES_CACHE[(account_id, conversation_id)] = (time.time(), formatted_messages, can_reply_calc)
    else:
        # Se a lista veio vazia mas já existia histórico válido em cache, usa o cache para manter estabilidade visual
        cached = _MESSAGES_CACHE.get((account_id, conversation_id))
        if cached and cached[1]:
            return {"status": "success", "payload": cached[1], "can_reply": cached[2]}

    return {"status": "success", "payload": formatted_messages, "can_reply": can_reply_calc}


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

    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    await run_in_threadpool(_validar_permissao_conta, user, account_id, db)
    db.close()

    resultado = await messaging_service.enviar_mensagem_central(
        conversation_id=conversation_id,
        account_id=account_id,
        user=user,
        content=content,
        is_private=is_private,
        files_payload=files_payload
    )

    # Invalida o cache imediatamente para que o recarregamento do chat traga a nova mensagem sem delay
    invalidar_cache_mensagens(account_id, conversation_id)

    return resultado


@router.post("/conversas/{account_id}/{conversation_id}/enviar-template")
async def enviar_template_conversa(
    account_id: int,
    conversation_id: int,
    payload: EnviarTemplateConversaRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Dispara um template oficial aprovado da Meta para o WhatsApp do cliente de uma conversa existente
    (ideal para reabertura de conversas fora da janela de 24 horas).
    """
    user = await run_in_threadpool(_obter_usuario_atual, request, db)
    await run_in_threadpool(_validar_permissao_conta, user, account_id, db)
    db.close()

    if not payload.template_name:
        raise HTTPException(status_code=400, detail="Nome do template é obrigatório.")

    # 1. Obter detalhes da conversa no Chatwoot
    conv_details = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
    if not conv_details:
        raise HTTPException(status_code=404, detail="Conversa não encontrada no Chatwoot.")

    c_dict = conv_details.get("payload") if isinstance(conv_details, dict) and "payload" in conv_details else conv_details
    phone = extract_phone_from_conversation(c_dict)
    contact_name = "Cliente"
    contact_email = None
    contact_id = None

    meta_sender = c_dict.get("meta", {}).get("sender") or {}
    if meta_sender:
        contact_name = meta_sender.get("name") or contact_name
        contact_email = meta_sender.get("email")
        contact_id = meta_sender.get("id")
        if not phone and meta_sender.get("phone_number"):
            phone = meta_sender.get("phone_number")

    if not phone and contact_id:
        c_info = await chatwoot_service._request("GET", f"contacts/{contact_id}", account_id=account_id)
        if c_info:
            c_info_payload = c_info.get("payload", c_info) if isinstance(c_info, dict) else c_info
            phone = extract_phone_from_contact_info(c_info_payload)
            if isinstance(c_info_payload, dict):
                contact_name = c_info_payload.get("name") or contact_name
                contact_email = c_info_payload.get("email") or contact_email

    if not phone:
        msgs_resp = await chatwoot_service._request("GET", f"conversations/{conversation_id}/messages", account_id=account_id)
        if msgs_resp:
            msgs_list = msgs_resp.get("payload") if isinstance(msgs_resp, dict) else msgs_resp
            if isinstance(msgs_list, list):
                for m in msgs_list:
                    s = m.get("sender", {})
                    if isinstance(s, dict) and s.get("phone_number"):
                        phone = s.get("phone_number")
                        if not contact_name or contact_name == "Cliente":
                            contact_name = s.get("name") or contact_name
                        break

    if not phone:
        raise HTTPException(status_code=400, detail="Não foi possível identificar o número de WhatsApp do cliente para envio do template.")

    params = list(payload.template_params or [])
    if not params and payload.template_name == "primeiro_contato":
        first_name = (contact_name.split()[0] if contact_name else "Cliente").title()
        params = [first_name]

    inbox_id = c_dict.get("inbox_id") or settings.CHATWOOT_INBOX_ID

    user_email = user.email if user else None
    user_nome = user.nome if user else "Atendente"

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

    # 2. Pré-trava o Typebot na Conta 1 para garantir que respostas não caiam no bot
    try:
        await lifecycle_service.travar_bot_conta_principal(
            phone,
            customer_name=contact_name,
            agent_id=agent_id_conta1,
            agent_email=user_email
        )
    except Exception as e:
        logger.warning(f"[SEND TEMPLATE] Erro na pré-trava do bot na Conta 1 para {phone}: {e}")

    # 3. Disparar template oficial via Meta WhatsApp API
    clean_digits = re.sub(r'[^0-9]', '', phone)
    email_fallback = contact_email or f"contato_{clean_digits}@janiopontes.com.br"

    enviado = await chatwoot_service.send_template_notification(
        name=contact_name,
        email=email_fallback,
        template_name=payload.template_name,
        phone_number=phone,
        template_params=params,
        agent_id=agent_id_conta,
        agent_email=user_email,
        agent_name=user_nome,
        account_id=account_id,
        inbox_id=inbox_id,
        contact_id=contact_id,
        conversation_id=conversation_id
    )

    if not enviado:
        raise HTTPException(status_code=500, detail="Falha ao enviar o template oficial pelo WhatsApp Meta.")

    # 4. Confirma trava anti-Typebot na Conta 1 e atualiza status na conta de departamento
    try:
        await lifecycle_service.travar_bot_conta_principal(
            phone,
            customer_name=contact_name,
            agent_id=agent_id_conta1,
            agent_email=user_email
        )
    except Exception as e:
        logger.warning(f"[SEND TEMPLATE] Erro ao confirmar trava do bot na Conta 1 para {phone}: {e}")

    try:
        await lifecycle_service.garantir_conversa_aberta(
            conversation_id=conversation_id,
            account_id=account_id,
            agent_id=agent_id_conta,
            agent_email=user_email,
            phone_number=phone
        )
    except Exception as e:
        logger.warning(f"[SEND TEMPLATE] Erro ao reabrir conversa #{conversation_id}: {e}")

    # Invalida o cache para que a listagem traga o envio do template imediatamente
    invalidar_cache_mensagens(account_id, conversation_id)

    return {
        "status": "success",
        "message": f"Template '{payload.template_name}' enviado com sucesso via WhatsApp.",
        "phone": phone
    }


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
