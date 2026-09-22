from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, model_validator
from typing import Optional
import logging

from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chatwoot", tags=["Chatwoot Routing"])


class RouteAreaRequest(BaseModel):
    telefone: Optional[str] = None
    nome: Optional[str] = "Cliente WhatsApp"
    email: Optional[str] = None
    area: Optional[str] = None  # DIRETORIA, SOCIETARIO, PESSOAL, FISCAL, CONTABIL
    mensagem_inicial: Optional[str] = None

    @model_validator(mode='before')
    @classmethod
    def normalize_fields(cls, values):
        if isinstance(values, dict):
            # Normalizar telefone
            if not values.get("telefone"):
                for alt in ("phone", "number", "phone_number", "celular", "whatsapp"):
                    if values.get(alt):
                        values["telefone"] = str(values[alt])
                        break
            # Normalizar nome
            if not values.get("nome"):
                for alt in ("name", "client_name", "nome_cliente"):
                    if values.get(alt):
                        values["nome"] = str(values[alt])
                        break
            # Normalizar área
            if not values.get("area"):
                for alt in ("department", "departamento", "setor", "destino"):
                    if values.get(alt):
                        values["area"] = str(values[alt])
                        break
        return values


@router.post("/rotear-area")
async def rotear_area(payload: RouteAreaRequest):
    """
    Endpoint chamado pelo Typebot quando o cliente escolhe a área de atendimento.
    Direciona a conversa para a Conta e Inbox do Chatwoot correspondentes.
    """
    logger.info(f"[ROTEAMENTO RECEBIDO] Payload processado: {payload.model_dump()}")
    if not payload.area:
        logger.error(f"[ROTEAMENTO ERRO] Nenhuma área informada no payload.")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"O campo 'area' é obrigatório. Áreas aceitas: {list(settings.CHATWOOT_AREA_ACCOUNTS.keys())}"
        )

    area_key = payload.area.upper().strip()
    
    account_id = settings.CHATWOOT_AREA_ACCOUNTS.get(area_key)
    inbox_id = settings.CHATWOOT_AREA_INBOXES.get(area_key)
    
    if not account_id:
        logger.error(f"[ROTEAMENTO ERRO] Área inválida ou não configurada: '{payload.area}'")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Área '{payload.area}' é inválida. Áreas aceitas: {list(settings.CHATWOOT_AREA_ACCOUNTS.keys())}"
        )

    logger.info(f"[ROTEAMENTO] Iniciando direcionamento para a área {area_key} (Conta ID: {account_id}, Inbox ID: {inbox_id}) | Cliente: {payload.nome} ({payload.telefone})")

    phone = (payload.telefone or "").strip()
    old_conv_id_to_resolve = None
    if not phone or phone.lower() in ("undefined", "null", "none", ""):
        logger.warning(f"[ROTEAMENTO FALLBACK] Telefone ausente ou inválido no payload ('{payload.telefone}'). Buscando conversa recente na Conta 1...")
        try:
            main_convs = await chatwoot_service._request("GET", "conversations?status=all", account_id=settings.CHATWOOT_ACCOUNT_ID)
            if main_convs and "data" in main_convs and main_convs["data"].get("payload"):
                first_conv = main_convs["data"]["payload"][0]
                old_conv_id_to_resolve = first_conv.get("id")
                meta_sender = first_conv.get("meta", {}).get("sender", {})
                recovered_phone = meta_sender.get("phone_number")
                if recovered_phone:
                    phone = recovered_phone
                    logger.info(f"[ROTEAMENTO FALLBACK SUCESSO] Telefone recuperado da conversa #{old_conv_id_to_resolve}: {phone}")
        except Exception as e:
            logger.error(f"[ROTEAMENTO FALLBACK ERRO] Falha ao recuperar telefone: {e}")
    else:
        # Se veio telefone no payload, também buscar conversa ativa na Conta 1 para resolver
        try:
            main_convs = await chatwoot_service._request("GET", "conversations?status=all", account_id=settings.CHATWOOT_ACCOUNT_ID)
            if main_convs and "data" in main_convs and main_convs["data"].get("payload"):
                for conv in main_convs["data"]["payload"]:
                    sender_phone = conv.get("meta", {}).get("sender", {}).get("phone_number")
                    if sender_phone and (sender_phone == phone or sender_phone.endswith(phone[-8:])):
                        if conv.get("status") in ("open", "pending", "bot"):
                            old_conv_id_to_resolve = conv.get("id")
                            break
        except Exception:
            pass

    # Se a conversa veio da Conta 1 e estamos indo para outra conta, mantemos aberta na Conta 1 para manter a janela de 24h ativa
    # if old_conv_id_to_resolve and settings.CHATWOOT_ACCOUNT_ID != account_id:
    #     logger.info(f"[ROTEAMENTO] Resolvendo conversa antiga #{old_conv_id_to_resolve} na Conta 1...")
    #     await chatwoot_service.toggle_conversation_status(old_conv_id_to_resolve, status="resolved", account_id=settings.CHATWOOT_ACCOUNT_ID)

    # 1. Obter ou criar contato na Conta da Área
    contact_id = await chatwoot_service.get_or_create_contact(
        name=payload.nome or "Cliente WhatsApp",
        email=payload.email,
        phone_number=phone,
        account_id=account_id,
        inbox_id=inbox_id
    )

    if not contact_id:
        logger.error(f"[ROTEAMENTO ERRO] Falha ao criar/obter contato na conta {account_id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Falha ao sincronizar contato na conta de destino do Chatwoot"
        )

    # 2. Criar/obter conversa na Conta da Área
    conversation_id = await chatwoot_service.get_or_create_conversation(
        contact_id=contact_id,
        account_id=account_id,
        inbox_id=inbox_id
    )

    if not conversation_id:
        logger.error(f"[ROTEAMENTO ERRO] Falha ao criar conversa na conta {account_id} para contato {contact_id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Falha ao abrir conversa na conta de destino do Chatwoot"
        )

    # 3. Enviar a mensagem inicial do cliente na conversa criada como mensagem INCOMING do cliente
    # Isso abre a janela de 24 horas na caixa de entrada do departamento!
    conteudo_msg = payload.mensagem_inicial or "Menu de atendimento acessado / Escolha efetuada"
    msg_payload = {
        "content": conteudo_msg,
        "message_type": "incoming",
        "private": False,
        "sender_id": contact_id
    }
    logger.info(f"[ROTEAMENTO] Injetando mensagem INCOMING (sender_id={contact_id}) na Conta {account_id} para abrir janela de 24h...")
    res_msg = await chatwoot_service._request(
        method="POST",
        endpoint=f"conversations/{conversation_id}/messages",
        data=msg_payload,
        account_id=account_id
    )
    if not res_msg:
        logger.warning(f"[ROTEAMENTO AVISO] Falha ao enviar mensagem INCOMING pura. Tentando fallback sem sender_id...")
        msg_payload_fallback = {
            "content": conteudo_msg,
            "message_type": "incoming",
            "private": False
        }
        await chatwoot_service._request(
            method="POST",
            endpoint=f"conversations/{conversation_id}/messages",
            data=msg_payload_fallback,
            account_id=account_id
        )

    logger.info(f"[ROTEAMENTO SUCESSO] Conversa {conversation_id} aberta na Conta {account_id} ({area_key})")
    
    return {
        "status": "success",
        "area": area_key,
        "account_id": account_id,
        "inbox_id": inbox_id,
        "contact_id": contact_id,
        "conversation_id": conversation_id
    }
