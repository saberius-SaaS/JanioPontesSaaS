from fastapi import APIRouter, HTTPException, Request, status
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
    conversation_id: Optional[int] = None
    contact_id: Optional[int] = None

    @model_validator(mode='before')
    @classmethod
    def normalize_fields(cls, values):
        if isinstance(values, dict):
            # Normalizar conversation_id
            if not values.get("conversation_id"):
                for alt in ("conv_id", "conversa_id", "id_conversa", "chat_id"):
                    if values.get(alt):
                        try:
                            values["conversation_id"] = int(values[alt])
                            break
                        except (ValueError, TypeError):
                            pass

            # Normalizar contact_id
            if not values.get("contact_id"):
                for alt in ("contato_id", "id_contato", "sender_id"):
                    if values.get(alt):
                        try:
                            values["contact_id"] = int(values[alt])
                            break
                        except (ValueError, TypeError):
                            pass

            # Normalizar telefone
            raw_phone = None
            for alt in ("telefone", "phone", "number", "phone_number", "celular", "whatsapp", "contact_phone", "numero", "wa_id", "sender_phone"):
                if values.get(alt):
                    raw_phone = str(values[alt]).strip()
                    break

            # Se o telefone for placeholder de template não substituído ou nulo
            if raw_phone:
                raw_lower = raw_phone.lower()
                if raw_lower in ("undefined", "null", "none", "", "{}") or "{{" in raw_lower or "}}" in raw_lower:
                    values["telefone"] = None
                else:
                    values["telefone"] = raw_phone
            else:
                values["telefone"] = None

            # Normalizar nome
            if not values.get("nome"):
                for alt in ("name", "client_name", "nome_cliente", "contact_name"):
                    if values.get(alt):
                        raw_nome = str(values[alt]).strip()
                        if raw_nome and "{{" not in raw_nome:
                            values["nome"] = raw_nome
                            break

            # Normalizar área
            raw_area = None
            for alt in ("area", "department", "departamento", "setor", "destino", "opcao", "option", "escolha"):
                if values.get(alt):
                    raw_area = str(values[alt]).strip()
                    break
            if raw_area:
                values["area"] = raw_area

            # Normalizar mensagem inicial
            if not values.get("mensagem_inicial"):
                for alt in ("message", "mensagem", "content", "texto"):
                    if values.get(alt):
                        values["mensagem_inicial"] = str(values[alt]).strip()
                        break

        return values


MAPA_SINONIMOS_AREA = {
    # Fiscal
    "1": "FISCAL",
    "FISCAL": "FISCAL",
    "DEPTO FISCAL": "FISCAL",
    "DEPTO. FISCAL": "FISCAL",
    "SETOR FISCAL": "FISCAL",

    # Pessoal
    "2": "PESSOAL",
    "PESSOAL": "PESSOAL",
    "DEPTO PESSOAL": "PESSOAL",
    "DEPTO. PESSOAL": "PESSOAL",
    "SETOR PESSOAL": "PESSOAL",
    "RH": "PESSOAL",
    "DP": "PESSOAL",

    # Societário
    "3": "SOCIETARIO",
    "SOCIETARIO": "SOCIETARIO",
    "SOCIETÁRIO": "SOCIETARIO",
    "DEPTO SOCIETARIO": "SOCIETARIO",
    "DEPTO. SOCIETARIO": "SOCIETARIO",
    "DEPTO SOCIETÁRIO": "SOCIETARIO",
    "DEPTO. SOCIETÁRIO": "SOCIETARIO",
    "SETOR SOCIETARIO": "SOCIETARIO",
    "SETOR SOCIETÁRIO": "SOCIETARIO",

    # Contábil
    "4": "CONTABIL",
    "CONTABIL": "CONTABIL",
    "CONTÁBIL": "CONTABIL",
    "DEPTO CONTABIL": "CONTABIL",
    "DEPTO. CONTABIL": "CONTABIL",
    "DEPTO CONTÁBIL": "CONTABIL",
    "DEPTO. CONTÁBIL": "CONTABIL",
    "SETOR CONTABIL": "CONTABIL",
    "SETOR CONTÁBIL": "CONTABIL",
    "CONTABILIDADE": "CONTABIL",

    # Diretoria
    "5": "DIRETORIA",
    "DIRETORIA": "DIRETORIA",
    "OUTROS": "DIRETORIA",
    "OUTROS ASSUNTOS": "DIRETORIA",
    "DIRETORIA / OUTROS": "DIRETORIA",
    "DIRETORIA / OUTROS ASSUNTOS": "DIRETORIA",
    "DIRETORIA/OUTROS": "DIRETORIA",
}


@router.post("/rotear-area")
async def rotear_area(payload: RouteAreaRequest, request: Request):
    """
    Endpoint chamado pelo Typebot quando o cliente escolhe a área de atendimento.
    Direciona a conversa para a Conta e Inbox do Chatwoot correspondentes.
    """
    import hmac
    import os

    expected_secret = os.getenv("TYPEBOT_WEBHOOK_SECRET", "").strip()
    received_secret = request.headers.get("X-Typebot-Webhook-Secret", "").strip()
    if expected_secret:
        if not received_secret or not hmac.compare_digest(received_secret, expected_secret):
            logger.warning("[ROTEAMENTO][SEC-007][LOG-ONLY] Header X-Typebot-Webhook-Secret ausente ou inválido.")
    else:
        logger.debug("[ROTEAMENTO][SEC-007][LOG-ONLY] TYPEBOT_WEBHOOK_SECRET não configurado.")

    logger.info(f"[ROTEAMENTO RECEBIDO] Payload processado: {payload.model_dump()}")
    if not payload.area:
        logger.error("[ROTEAMENTO ERRO] Nenhuma área informada no payload.")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"O campo 'area' é obrigatório. Áreas aceitas: {list(settings.CHATWOOT_AREA_ACCOUNTS.keys())}"
        )

    area_raw = payload.area.upper().strip()
    area_key = MAPA_SINONIMOS_AREA.get(area_raw)

    if not area_key:
        # Fallback de normalização de acentos simples
        area_limpa = area_raw.replace("Á", "A").replace("É", "E").replace("Í", "I").replace("Ó", "O").replace("Ú", "U")
        area_key = MAPA_SINONIMOS_AREA.get(area_limpa)

    if not area_key:
        # Tentar verificar se alguma chave oficial de CHATWOOT_AREA_ACCOUNTS está contida
        for k in settings.CHATWOOT_AREA_ACCOUNTS.keys():
            if k in area_raw:
                area_key = k
                break

    account_id = settings.CHATWOOT_AREA_ACCOUNTS.get(area_key) if area_key else None
    inbox_id = settings.CHATWOOT_AREA_INBOXES.get(area_key) if area_key else None

    if not account_id:
        logger.error(f"[ROTEAMENTO ERRO] Área inválida ou não configurada: '{payload.area}'")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Área '{payload.area}' é inválida. Áreas aceitas: {list(settings.CHATWOOT_AREA_ACCOUNTS.keys())}"
        )

    logger.info(f"[ROTEAMENTO] Iniciando direcionamento para a área {area_key} (Conta ID: {account_id}, Inbox ID: {inbox_id}) | Cliente: {payload.nome} ({payload.telefone})")

    phone = (payload.telefone or "").strip()
    old_conv_id_to_resolve = payload.conversation_id
    recovered_name = None

    # Resolução robusta de telefone caso não tenha vindo no payload
    if not phone or phone.lower() in ("undefined", "null", "none", ""):
        logger.warning(f"[ROTEAMENTO FALLBACK] Telefone ausente ou inválido no payload ('{payload.telefone}'). Iniciando busca profunda...")
        try:
            # 0. Verificar cache em memória alimentado pelo Webhook em tempo real
            if payload.conversation_id:
                cached_conv = chatwoot_service.obter_conversa_cache(payload.conversation_id)
                if cached_conv and cached_conv.get("phone_number"):
                    phone = cached_conv["phone_number"]
                    old_conv_id_to_resolve = payload.conversation_id
                    recovered_name = cached_conv.get("name")
                    logger.info(f"[ROTEAMENTO CACHE SUCESSO] Telefone recuperado do cache por conversation_id #{payload.conversation_id}: {phone}")

            if not phone:
                cached_last = chatwoot_service.obter_ultima_conta_1()
                if cached_last and cached_last.get("phone_number"):
                    phone = cached_last["phone_number"]
                    old_conv_id_to_resolve = cached_last.get("conversation_id")
                    recovered_name = cached_last.get("name")
                    logger.info(f"[ROTEAMENTO CACHE SUCESSO] Telefone recuperado do cache da última conversa Conta 1 (#{old_conv_id_to_resolve}): {phone}")

            # 1. Se informou conversation_id diretamente via API
            if not phone and payload.conversation_id:
                conv_data = await chatwoot_service._request("GET", f"conversations/{payload.conversation_id}", account_id=settings.CHATWOOT_ACCOUNT_ID)
                if conv_data:
                    c_dict = conv_data.get("payload", conv_data)
                    from app.core.chatwoot_service import extract_phone_from_conversation, extract_phone_from_contact_info
                    phone = extract_phone_from_conversation(c_dict)
                    if not phone:
                        c_id = c_dict.get("contact", {}).get("id") or c_dict.get("meta", {}).get("sender", {}).get("id")
                        if c_id:
                            c_info = await chatwoot_service._request("GET", f"contacts/{c_id}", account_id=settings.CHATWOOT_ACCOUNT_ID)
                            phone = extract_phone_from_contact_info(c_info)
                            if c_info:
                                recovered_name = (c_info.get("payload", c_info) or {}).get("name")

            # 2. Se informou contact_id diretamente
            if not phone and payload.contact_id:
                from app.core.chatwoot_service import extract_phone_from_contact_info
                c_info = await chatwoot_service._request("GET", f"contacts/{payload.contact_id}", account_id=settings.CHATWOOT_ACCOUNT_ID)
                phone = extract_phone_from_contact_info(c_info)
                if c_info:
                    recovered_name = (c_info.get("payload", c_info) or {}).get("name")

            # 3. Varredura inteligente das conversas mais recentes na Conta 1
            if not phone:
                from app.core.chatwoot_service import extract_phone_from_conversation, extract_phone_from_contact_info
                main_convs = await chatwoot_service._request("GET", "conversations?status=all", account_id=settings.CHATWOOT_ACCOUNT_ID)
                payload_convs = extract_conversations_payload(main_convs)
                if payload_convs and isinstance(payload_convs, list):
                    # Ordenar pela mais recente
                    sorted_convs = sorted(
                        payload_convs,
                        key=lambda c: c.get("last_activity_at") or c.get("timestamp") or c.get("id") or 0,
                        reverse=True
                    )
                    for conv in sorted_convs[:10]:
                        cand_phone = extract_phone_from_conversation(conv)
                        if cand_phone:
                            phone = cand_phone
                            old_conv_id_to_resolve = conv.get("id")
                            recovered_name = conv.get("meta", {}).get("sender", {}).get("name")
                            break
                        # Se não achou no objeto resumido da listagem, consultar o contato
                        c_id = conv.get("contact", {}).get("id") or conv.get("meta", {}).get("sender", {}).get("id") or conv.get("contact_inbox", {}).get("contact_id")
                        if c_id:
                            c_info = await chatwoot_service._request("GET", f"contacts/{c_id}", account_id=settings.CHATWOOT_ACCOUNT_ID)
                            cand_phone = extract_phone_from_contact_info(c_info)
                            if cand_phone:
                                phone = cand_phone
                                old_conv_id_to_resolve = conv.get("id")
                                if c_info:
                                    recovered_name = (c_info.get("payload", c_info) or {}).get("name")
                                break

            if phone:
                logger.info(f"[ROTEAMENTO FALLBACK SUCESSO] Telefone recuperado com sucesso: {phone} (Conversa #{old_conv_id_to_resolve})")
        except Exception as e:
            logger.error(f"[ROTEAMENTO FALLBACK ERRO] Falha ao recuperar telefone: {e}")
    else:
        # Se veio telefone no payload, buscar a conversa ativa na Conta 1 para controle do bot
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

    client_name = payload.nome if payload.nome != "Cliente WhatsApp" else (recovered_name or payload.nome or "Cliente WhatsApp")

    # 1. Travar Typebot na Conta 1 para não interferir nas respostas do cliente
    if old_conv_id_to_resolve and settings.CHATWOOT_ACCOUNT_ID != account_id:
        logger.info(f"[ROTEAMENTO] Desativando Typebot na conversa #{old_conv_id_to_resolve} da Conta 1...")
        await chatwoot_service.toggle_conversation_status(old_conv_id_to_resolve, status="open", account_id=settings.CHATWOOT_ACCOUNT_ID)
        await chatwoot_service.assign_to_default_agent(old_conv_id_to_resolve, account_id=settings.CHATWOOT_ACCOUNT_ID)
        await chatwoot_service.add_conversation_labels(old_conv_id_to_resolve, ["sistema", "proativo"], account_id=settings.CHATWOOT_ACCOUNT_ID)
    elif phone and settings.CHATWOOT_ACCOUNT_ID != account_id:
        await chatwoot_service.ensure_main_account_bot_lock(phone, customer_name=client_name)

    # 2. Obter ou criar contato na Conta da Área de Destino
    contact_id = await chatwoot_service.get_or_create_contact(
        name=client_name,
        email=payload.email,
        phone_number=phone or payload.telefone,
        account_id=account_id,
        inbox_id=inbox_id
    )

    if not contact_id:
        logger.error(f"[ROTEAMENTO ERRO] Falha ao criar/obter contato na conta {account_id} para telefone '{phone or payload.telefone}'")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha ao sincronizar contato na conta de destino do Chatwoot (Conta #{account_id})"
        )

    # 3. Criar/obter conversa na Conta da Área e garantir que está ABERTA (status="open")
    conversation_id = await chatwoot_service.get_or_create_conversation(
        contact_id=contact_id,
        account_id=account_id,
        inbox_id=inbox_id
    )

    if not conversation_id:
        logger.error(f"[ROTEAMENTO ERRO] Falha ao criar conversa na conta {account_id} para contato {contact_id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha ao abrir conversa na conta de destino do Chatwoot (Conta #{account_id})"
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

    # 4. Enviar a mensagem inicial do cliente no endpoint do Meta Webhook para a inbox da área
    # Isso abre a janela de 24 horas (can_reply: True) na caixa de entrada do departamento!
    conteudo_msg = payload.mensagem_inicial or f"Menu de atendimento acessado / Escolha efetuada: Setor {area_key.capitalize()}"
    inbox_phone = settings.CHATWOOT_AREA_INBOX_PHONES.get(area_key, "+553433186219")

    logger.info(f"[ROTEAMENTO] Injetando mensagem INCOMING via Meta Webhook (inbox_phone={inbox_phone}) na Conta {account_id} para abrir janela de 24h...")
    await chatwoot_service.inject_incoming_whatsapp_message(
        inbox_phone_number=inbox_phone,
        customer_phone=phone or "+5534999999999",
        customer_name=client_name,
        content=conteudo_msg
    )

    # 5. Registrar no cache em memória para acelerar encaminhamentos subsequentes
    if phone:
        chatwoot_service.registrar_ativo_departamento(phone, account_id, conversation_id)

    # 6. Encerrar preventivamente conversas residuais em OUTROS departamentos (ex: Diretoria)
    # Isso garante que a conversa da área recém-escolhida seja a ÚNICA ativa para este cliente!
    if phone:
        for other_area, other_acc in settings.CHATWOOT_AREA_ACCOUNTS.items():
            if other_acc not in (account_id, settings.CHATWOOT_ACCOUNT_ID):
                try:
                    await chatwoot_service.resolve_other_conversations_for_phone(
                        phone_number=phone,
                        keep_conversation_id=0,
                        account_id=other_acc
                    )
                except Exception as e:
                    logger.warning(f"[ROTEAMENTO] Erro ao limpar residual de {other_area} (Conta #{other_acc}): {e}")

    logger.info(f"[ROTEAMENTO SUCESSO] Conversa #{conversation_id} aberta com sucesso na Conta {account_id} ({area_key})")

    return {
        "status": "success",
        "area": area_key,
        "account_id": account_id,
        "inbox_id": inbox_id,
        "contact_id": contact_id,
        "conversation_id": conversation_id
    }
