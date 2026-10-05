from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, model_validator
from typing import Optional
import logging

from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service, extract_conversations_payload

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
        logger.error("[ROTEAMENTO ERRO] Nenhuma área informada no payload.")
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
            payload_convs = extract_conversations_payload(main_convs)
            if payload_convs:
                first_conv = payload_convs[0]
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
            payload_convs = extract_conversations_payload(main_convs)
            for conv in payload_convs:
                sender_phone = conv.get("meta", {}).get("sender", {}).get("phone_number")
                if sender_phone and (sender_phone == phone or sender_phone.endswith(phone[-8:])):
                    if conv.get("status") in ("open", "pending", "bot"):
                        old_conv_id_to_resolve = conv.get("id")
                        break
        except Exception:
            pass

    # Se a conversa veio da Conta 1 e estamos indo para a conta do departamento, desativamos o Typebot na Conta 1 (marcando como open e atribuindo etiqueta de controle)
    if old_conv_id_to_resolve and settings.CHATWOOT_ACCOUNT_ID != account_id:
        logger.info(f"[ROTEAMENTO] Desativando Typebot na conversa #{old_conv_id_to_resolve} da Conta 1 (atribuindo status open e etiquetas sistema/proativo)...")
        await chatwoot_service.toggle_conversation_status(old_conv_id_to_resolve, status="open", account_id=settings.CHATWOOT_ACCOUNT_ID)
        await chatwoot_service.assign_to_default_agent(old_conv_id_to_resolve, account_id=settings.CHATWOOT_ACCOUNT_ID)
        await chatwoot_service.add_conversation_labels(old_conv_id_to_resolve, ["sistema", "proativo"], account_id=settings.CHATWOOT_ACCOUNT_ID)
    elif phone and settings.CHATWOOT_ACCOUNT_ID != account_id:
        await chatwoot_service.ensure_main_account_bot_lock(phone, customer_name=payload.nome)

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

    # 2. Criar/obter conversa na Conta da Área e garantir que está ABERTA (status="open")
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

    # Garantir expressamente que o status da conversa na conta de destino está ABERTO
    await chatwoot_service.toggle_conversation_status(conversation_id, status="open", account_id=account_id)

    # Atribuir inicialmente a conversa ao Sistema SaaS (tecnologia@janiopontes.com.br / ID 12)
    sistema_agent_id = await chatwoot_service.get_agent_by_email(
        email="tecnologia@janiopontes.com.br",
        account_id=account_id
    )
    if sistema_agent_id:
        await chatwoot_service.assign_to_agent_id(conversation_id, sistema_agent_id, account_id=account_id)
    await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"], account_id=account_id)

    # 3. Enviar a mensagem inicial do cliente no endpoint do Meta Webhook para a inbox da área
    # Isso abre a janela de 24 horas (can_reply: True) na caixa de entrada do departamento!
    conteudo_msg = payload.mensagem_inicial or f"Menu de atendimento acessado / Escolha efetuada: Setor {area_key.capitalize()}"
    inbox_phone = settings.CHATWOOT_AREA_INBOX_PHONES.get(area_key, "+553433186219")
    
    logger.info(f"[ROTEAMENTO] Injetando mensagem INCOMING via Meta Webhook (inbox_phone={inbox_phone}) na Conta {account_id} para abrir janela de 24h...")
    await chatwoot_service.inject_incoming_whatsapp_message(
        inbox_phone_number=inbox_phone,
        customer_phone=phone or "+5534999999999",
        customer_name=payload.nome or "Cliente WhatsApp",
        content=conteudo_msg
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
