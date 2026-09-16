from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
import logging
import json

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
    conversation = payload.get("conversation", {})
    labels = conversation.get("labels", []) or payload.get("labels", [])
    
    logger.info(f"[TRANSFER DEBUG] Labels extraídas: {labels} (tipo: {type(labels).__name__})")
    
    target_area = None
    for label in labels:
        if isinstance(label, str) and label.startswith("transferir_"):
            target_area = label.replace("transferir_", "").upper().strip()
            break
            
    if not target_area or target_area not in settings.CHATWOOT_AREA_ACCOUNTS:
        logger.info(f"[TRANSFER DEBUG] Sem etiqueta de transferência válida. target_area={target_area}, areas_config={list(settings.CHATWOOT_AREA_ACCOUNTS.keys())}")
        return

    meta_account_id = settings.CHATWOOT_AREA_ACCOUNTS[target_area]
    meta_inbox_id = settings.CHATWOOT_AREA_INBOXES[target_area]
    current_account_id = payload.get("account", {}).get("id") or conversation.get("account_id")

    logger.info(f"[TRANSFER DEBUG] target_area={target_area}, current_account={current_account_id}, dest_account={meta_account_id}")

    # Evita re-transferir se já estiver na conta de destino
    if current_account_id == meta_account_id:
        logger.info(f"[TRANSFER DEBUG] Já está na conta de destino. Ignorando.")
        return

    meta_contact = conversation.get("meta", {}).get("sender", {}) or payload.get("sender", {})
    phone_number = meta_contact.get("phone_number")
    contact_name = meta_contact.get("name", "Cliente WhatsApp")
    contact_email = meta_contact.get("email")

    logger.info(f"[TRANSFER DEBUG] meta_contact={meta_contact}, phone={phone_number}")

    # Fallback: Buscar telefone direto da API do Chatwoot via contact_id se ausente no payload
    if not phone_number and (meta_contact.get("id") or conversation.get("contact_inbox", {}).get("contact_id")):
        c_id = meta_contact.get("id") or conversation.get("contact_inbox", {}).get("contact_id")
        logger.info(f"[TRANSFER DEBUG] Buscando telefone via API para contact_id={c_id}")
        contact_info = await chatwoot_service._request("GET", f"contacts/{c_id}", account_id=current_account_id)
        if contact_info:
            contact_data = contact_info.get("payload", contact_info)
            phone_number = contact_data.get("phone_number")
            contact_name = contact_data.get("name") or contact_name
            contact_email = contact_data.get("email") or contact_email
            logger.info(f"[TRANSFER DEBUG] Telefone obtido via API: {phone_number}")

    if not phone_number:
        logger.warning(f"[TRANSFERÊNCIA AVISO] Impossível transferir conversa {conversation.get('id')}: telefone ausente (contact_id: {meta_contact.get('id')}).")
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
        else:
            logger.error(f"[TRANSFERÊNCIA ERRO] Falha ao criar conversa na conta {meta_account_id}")
    else:
        logger.error(f"[TRANSFERÊNCIA ERRO] Falha ao criar/obter contato na conta {meta_account_id}")


from app.services.router_bot import classificar_mensagem_cliente, MENU_TEXT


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
        account_id = payload.get("account", {}).get("id") or conversation.get("account_id")
        
        # 1. Tratar mensagens enviadas pelo próprio agente (proativas ou comandos de transferência)
        if message_type in ("outgoing", "template") and conversation_id:
            assignee_id = conversation.get("assignee_id")
            sender_id = sender.get("id")
            
            # Verifica se quem enviou foi um User (agente do Chatwoot)
            is_user = sender.get("type") in ("user", "User")
            if not is_user and "email" in sender and "role" in sender:
                is_user = True

            # Dicionário de atalhos rápidos (#f, #fiscal, etc.) -> (tag, nome_amigavel)
            ATALHOS_TRANSFERENCIA = {
                "#f": ("transferir_fiscal", "Fiscal"),
                "#fiscal": ("transferir_fiscal", "Fiscal"),
                "#s": ("transferir_societario", "Societário"),
                "#societario": ("transferir_societario", "Societário"),
                "#p": ("transferir_pessoal", "Pessoal"),
                "#pessoal": ("transferir_pessoal", "Pessoal"),
                "#c": ("transferir_contabil", "Contábil"),
                "#contabil": ("transferir_contabil", "Contábil"),
                "#d": ("transferir_diretoria", "Diretoria"),
                "#diretoria": ("transferir_diretoria", "Diretoria"),
            }

            content_clean = (content or "").strip().lower()
            if is_user and content_clean in ATALHOS_TRANSFERENCIA:
                tag, nome_area = ATALHOS_TRANSFERENCIA[content_clean]
                acc_id = account_id
                logger.info(f"[ATALHO TRANSFERÊNCIA] Comando '{content_clean}' detectado na conversa {conversation_id} (Conta {acc_id}). Aplicando tag '{tag}'...")
                
                # Enviar mensagem pública ao cliente substituindo o comando curto por uma mensagem amigável
                await chatwoot_service._request(
                    method="POST",
                    endpoint=f"conversations/{conversation_id}/messages",
                    data={
                        "content": f"Aguarde um instante, estou transferindo o seu atendimento para o setor {nome_area}.",
                        "message_type": "outgoing",
                        "private": False
                    },
                    account_id=acc_id
                )
                
                # Adicionar etiqueta de transferência
                await chatwoot_service.add_conversation_labels(conversation_id, [tag], account_id=acc_id)
                
                # Montar o payload preservando todos os dados de sender, meta e contato
                payload_mock = dict(payload)
                conv_data = dict(conversation) if conversation else {}
                conv_data["id"] = conversation_id
                conv_data["account_id"] = acc_id
                conv_data["labels"] = [tag]

                # Garantir que o meta/sender do payload original seja preservado
                if "meta" not in conv_data or not conv_data["meta"]:
                    conv_data["meta"] = {"sender": payload.get("sender", {})}
                
                payload_mock["conversation"] = conv_data
                
                # Se ainda assim faltar informações do contato, busca a conversa na API
                if not conv_data.get("meta", {}).get("sender", {}).get("phone_number"):
                    full_conv = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=acc_id)
                    if full_conv:
                        fetched_conv = full_conv.get("payload", full_conv)
                        fetched_conv["labels"] = [tag]
                        payload_mock["conversation"] = fetched_conv

                await processar_transferencia_entre_contas(payload_mock)
                return

            if not assignee_id and is_user and sender_id:
                logger.info(f"[CHATWOOT PROATIVO] Agente {sender.get('name')} iniciou a conversa {conversation_id}. Atribuindo a ele preventivamente.")
                await chatwoot_service.assign_to_agent_id(conversation_id, sender_id)
                await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"])

        # 2. Lógica para mensagens enviadas pelo cliente (incoming)
        if message_type == "incoming" and conversation_id:
            logger.info(f"[BACKGROUND] Processando mensagem de {sender.get('name')}: {content} na conversa {conversation_id} (Conta {account_id})")
            
            # Se for a conta principal (Diretoria / Account ID 2 ou 1), aplicar Roteamento Automático
            diretoria_account_id = settings.CHATWOOT_AREA_ACCOUNTS.get("diretoria", 2)
            if account_id == diretoria_account_id:
                # Verificar se a conversa já tem etiquetas de desativação do bot (sistema, proativo)
                labels = conversation.get("labels") or []
                if "proativo" not in labels and "sistema" not in labels:
                    tag, nome_area = classificar_mensagem_cliente(content)
                    if tag and nome_area:
                        logger.info(f"[ROUTER BOT AUTOMÁTICO] Intenção identificada ('{content}') -> Setor {nome_area}. Transferindo conversa {conversation_id}...")
                        await chatwoot_service._request(
                            method="POST",
                            endpoint=f"conversations/{conversation_id}/messages",
                            data={
                                "content": f"Entendido! Estou direcionando seu atendimento para o setor {nome_area}. Um instante por favor.",
                                "message_type": "outgoing",
                                "private": False
                            },
                            account_id=account_id
                        )
                        await chatwoot_service.add_conversation_labels(conversation_id, [tag], account_id=account_id)
                        
                        payload_mock = dict(payload)
                        conv_data = dict(conversation) if conversation else {}
                        conv_data["id"] = conversation_id
                        conv_data["account_id"] = account_id
                        conv_data["labels"] = [tag]

                        if "meta" not in conv_data or not conv_data["meta"]:
                            conv_data["meta"] = {"sender": payload.get("sender", {})}
                        
                        payload_mock["conversation"] = conv_data
                        
                        if not conv_data.get("meta", {}).get("sender", {}).get("phone_number"):
                            full_conv = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
                            if full_conv:
                                fetched_conv = full_conv.get("payload", full_conv)
                                fetched_conv["labels"] = [tag]
                                payload_mock["conversation"] = fetched_conv

                        await processar_transferencia_entre_contas(payload_mock)
                        return
                    else:
                        # Se não identificou a intenção e a conversa não está atribuída, exibe o menu interativo
                        if not conversation.get("assignee_id"):
                            logger.info(f"[ROUTER BOT MENU] Exibindo menu numérico para mensagem ambígua na conversa {conversation_id}...")
                            await chatwoot_service._request(
                                method="POST",
                                endpoint=f"conversations/{conversation_id}/messages",
                                data={
                                    "content": MENU_TEXT,
                                    "message_type": "outgoing",
                                    "private": False
                                },
                                account_id=account_id
                            )
                            return

            # Fallback histórico para mensagens ativas
            history = await chatwoot_service.get_conversation_messages(conversation_id)
            is_proactive = False
            
            if history:
                messages_list = history if isinstance(history, list) else history.get("payload", [])
                if isinstance(messages_list, list) and messages_list:
                    sorted_msgs = sorted(messages_list, key=lambda m: m.get("id", 0))
                    first_msg_type = sorted_msgs[0].get("message_type")
                    is_proactive = first_msg_type in ("outgoing", "template")
            
            if is_proactive:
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
    
    # DEBUG: Log do payload completo para diagnosticar problemas de transferência
    event_type = payload.get("event")
    conv = payload.get("conversation", {})
    logger.warning(f"[WEBHOOK DEBUG] event={event_type} | conv_id={conv.get('id')} | account_id={payload.get('account', {}).get('id')} | labels={conv.get('labels')} | changed_attrs={payload.get('changed_attributes')}")
    
    # Executa de forma síncrona para evitar que o Agent Bot responda antes da mudança de status
    await processar_evento_chatwoot(payload)
            
    return {"status": "success"}

