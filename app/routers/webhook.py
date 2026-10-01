from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
import logging

from app.database import get_db
from app.core.chatwoot_service import (
    chatwoot_service,
    _phones_match,
    extract_conversations_payload,
    extract_phone_from_contact_info,
    extract_phone_from_conversation
)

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
        logger.info("[TRANSFER DEBUG] Já está na conta de destino. Ignorando.")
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
            # 3. Buscar histórico recente da conversa de origem para anexar como Nota Privada
            old_conv_id = conversation.get("id")
            historico_texto = ""
            if old_conv_id and current_account_id:
                history_resp = await chatwoot_service.get_conversation_messages(old_conv_id, account_id=current_account_id)
                if history_resp:
                    messages_list = history_resp if isinstance(history_resp, list) else history_resp.get("payload", [])
                    if isinstance(messages_list, list) and messages_list:
                        # Pegar as últimas 6 mensagens ordenadas cronologicamente
                        sorted_msgs = sorted(messages_list, key=lambda m: m.get("id", 0))[-6:]
                        linhas_historico = []
                        for msg in sorted_msgs:
                            m_content = msg.get("content") or ""
                            # Ignorar mensagens privadas ou de comandos internos
                            if msg.get("private") or m_content.startswith("#"):
                                continue
                            sender_info = msg.get("sender", {})
                            nome_remetente = sender_info.get("name") or ("Cliente" if msg.get("message_type") == "incoming" else "Atendente")
                            linhas_historico.append(f"• {nome_remetente}: {m_content}")
                        if linhas_historico:
                            historico_texto = "\n" + "\n".join(linhas_historico)

            # Mapeamento do nome amigável da conta de origem e destino
            MAPA_ID_AREAS = {
                v: k.capitalize() for k, v in settings.CHATWOOT_AREA_ACCOUNTS.items()
            }
            # Ajustar acentos amigáveis nos nomes das áreas
            NOMES_EXIBICAO = {
                "Diretoria": "Diretoria",
                "Societario": "Societário",
                "Pessoal": "Pessoal",
                "Fiscal": "Fiscal",
                "Contabil": "Contábil"
            }

            nome_area_origem = MAPA_ID_AREAS.get(current_account_id, "Diretoria")
            nome_area_origem = NOMES_EXIBICAO.get(nome_area_origem, nome_area_origem)

            nome_area_destino = target_area.capitalize()
            nome_area_destino = NOMES_EXIBICAO.get(nome_area_destino, nome_area_destino)

            conteudo_nota = f"🔄 [Atendimento Transferido] - Conversa vinda de {nome_area_origem} e transferida para {nome_area_destino}."
            if historico_texto:
                conteudo_nota += f"\n\n📋 **Histórico Recente:**{historico_texto}"

            # Adicionar Nota Privada com o histórico no novo atendimento
            await chatwoot_service._request(
                method="POST",
                endpoint=f"conversations/{new_conv_id}/messages",
                data={
                    "content": conteudo_nota,
                    "message_type": "outgoing",
                    "private": True
                },
                account_id=meta_account_id
            )

            # 4. Injetar mensagem Meta Webhook no inbox da área de destino para abrir a janela de 24h (can_reply: True)
            target_inbox_phone = settings.CHATWOOT_AREA_INBOX_PHONES.get(target_area, "+553433186219")
            msg_transferencia = f"Atendimento transferido de {nome_area_origem} para o setor {nome_area_destino}."
            await chatwoot_service.inject_incoming_whatsapp_message(
                inbox_phone_number=target_inbox_phone,
                customer_phone=phone_number,
                customer_name=contact_name,
                content=msg_transferencia
            )

            # 5. Garantir que a conversa na área de destino está ABERTA
            await chatwoot_service.toggle_conversation_status(new_conv_id, status="open", account_id=meta_account_id)

            # 6. Encerrar a conversa na conta de origem da transferência
            if current_account_id and old_conv_id:
                await chatwoot_service.toggle_conversation_status(old_conv_id, status="resolved", account_id=current_account_id)
            
            logger.info(f"[TRANSFERÊNCIA SUCESSO] Conversa {new_conv_id} aberta na Conta {meta_account_id} ({target_area}) com janela 24h ativada.")
        else:
            logger.error(f"[TRANSFERÊNCIA ERRO] Falha ao criar conversa na conta {meta_account_id}")
    else:
        logger.error(f"[TRANSFERÊNCIA ERRO] Falha ao criar/obter contato na conta {meta_account_id}")




async def sincronizar_contato_entre_contas(payload: dict):
    """Sincroniza contatos novos ou atualizados da conta principal para as demais contas"""
    event_type = payload.get("event")
    if event_type not in ("contact_created", "contact_updated"):
        return

    account_id = payload.get("account", {}).get("id") or payload.get("account_id")
    main_account = settings.CHATWOOT_ACCOUNT_ID
    
    if account_id and account_id == main_account:
        name = payload.get("name")
        email = payload.get("email")
        phone = payload.get("phone_number")
        
        if not name and not phone and not email:
            return

        all_accounts = list(set(settings.CHATWOOT_AREA_ACCOUNTS.values()))
        target_accounts = [acc for acc in all_accounts if acc != main_account]
        
        logger.info(f"[SYNC CONTATO WEBHOOK] Replicando contato '{name}' ({phone or email}) para contas: {target_accounts}")
        for target_acc in target_accounts:
            try:
                await chatwoot_service.get_or_create_contact(
                    name=name or "Contato Sem Nome",
                    email=email or "",
                    phone_number=phone,
                    account_id=target_acc
                )
            except Exception as e:
                logger.error(f"[SYNC CONTATO ERRO] Falha ao replicar para conta #{target_acc}: {e}")


async def sincronizar_encerramento_de_conversa(payload: dict):
    """
    Quando uma conversa em uma conta de departamento (Contas 2 a 6) for encerrada (status: resolved),
    também encerra a conversa correspondente na Conta 1 (Principal).
    """
    event_type = payload.get("event")
    if event_type not in ("conversation_updated", "conversation_status_changed"):
        return

    account_id = payload.get("account", {}).get("id") or payload.get("conversation", {}).get("account_id")
    main_account = settings.CHATWOOT_ACCOUNT_ID
    
    # Executa apenas para contas de área (diferentes da Conta 1)
    if not account_id or account_id == main_account:
        return

    conversation = payload.get("conversation", {})
    new_status = conversation.get("status") or payload.get("status")
    
    if new_status == "resolved":
        meta_sender = conversation.get("meta", {}).get("sender", {})
        phone_number = meta_sender.get("phone_number")
        
        if phone_number:
            logger.info(f"[ENCERRAMENTO DEPARTAMENTO] Conversa {conversation.get('id')} na Conta {account_id} foi resolvida. Buscando conversa aberta na Conta 1 para encerrar...")
            try:
                main_convs = await chatwoot_service._request("GET", "conversations?status=all", account_id=main_account)
                payload_convs = extract_conversations_payload(main_convs)
                for m_conv in payload_convs:
                    if isinstance(m_conv, dict) and m_conv.get("status") in ("open", "pending", "bot"):
                        m_phone = m_conv.get("meta", {}).get("sender", {}).get("phone_number")
                        if m_phone and _phones_match(m_phone, phone_number):
                            m_id = m_conv.get("id")
                            logger.info(f"[ENCERRAMENTO SUCESSO] Resolvendo conversa #{m_id} na Conta 1...")
                            await chatwoot_service.toggle_conversation_status(m_id, status="resolved", account_id=main_account)
                            await chatwoot_service.add_conversation_labels(m_id, [], account_id=main_account)
            except Exception as e:
                logger.error(f"[ENCERRAMENTO ERRO] Falha ao encerrar conversa na Conta 1: {e}")


async def processar_evento_chatwoot(payload: dict):
    """Processa o evento em background para liberar o webhook imediatamente"""
    event_type = payload.get("event")
    
    # Sincronização em tempo real de contatos
    if event_type in ("contact_created", "contact_updated"):
        await sincronizar_contato_entre_contas(payload)

    # Verificação de transferência por etiquetas e encerramento de conversas
    if event_type in ("conversation_updated", "conversation_status_changed", "message_created"):
        await processar_transferencia_entre_contas(payload)
        await sincronizar_encerramento_de_conversa(payload)

    if event_type == "message_created":
        message_type = payload.get("message_type")
        content = payload.get("content")
        sender = payload.get("sender") or {}
        conversation = payload.get("conversation") or {}
        conversation_id = conversation.get("id")
        account_id = payload.get("account", {}).get("id") or conversation.get("account_id")
        
        # 1. Tratar mensagens enviadas pelo próprio agente (proativas ou comandos de transferência)
        if message_type in ("outgoing", "template") and conversation_id:
            assignee_id = conversation.get("assignee_id")
            sender = sender or {}
            sender_id = sender.get("id")
            
            # Verifica se quem enviou foi um User (agente do Chatwoot)
            is_user = sender.get("type") in ("user", "User") if isinstance(sender, dict) else False
            if isinstance(sender, dict) and not is_user and "email" in sender and "role" in sender:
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

            # Sempre marcar conversas com envio proativo/template com etiquetas de controle para evitar intervenção do Typebot
            logger.info(f"[CHATWOOT PROATIVO] Mensagem de saída ({message_type}) na conversa {conversation_id} (Conta {account_id}). Atribuindo etiquetas proativo/sistema.")
            await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"], account_id=account_id)
            if not assignee_id and is_user and sender_id:
                await chatwoot_service.assign_to_agent_id(conversation_id, sender_id, account_id=account_id)

        # 2. Lógica para mensagens enviadas pelo cliente (incoming)
        if message_type == "incoming" and conversation_id:
            logger.info(f"[BACKGROUND] Processando mensagem de {sender.get('name')}: {content} na conversa {conversation_id} (Conta {account_id})")

            # Encaminhar mensagens recebidas para a conversa aberta do cliente no departamento correto
            phone_number = sender.get("phone_number") or conversation.get("meta", {}).get("sender", {}).get("phone_number")
            
            # Fallback 1: Buscar telefone do contato via contact_id se ausente
            if not phone_number and (sender.get("id") or conversation.get("contact_inbox", {}).get("contact_id")):
                c_id = sender.get("id") or conversation.get("contact_inbox", {}).get("contact_id")
                try:
                    c_info = await chatwoot_service._request("GET", f"contacts/{c_id}", account_id=account_id)
                    if c_info:
                        phone_number = extract_phone_from_contact_info(c_info)
                except Exception as e:
                    logger.error(f"[ROTEAMENTO MENSAGEM] Erro ao buscar telefone do contato #{c_id}: {e}")

            # Fallback 2: Buscar detalhes da própria conversa via API se telefone continuar ausente
            if not phone_number and conversation_id:
                try:
                    conv_info = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
                    if conv_info:
                        c_meta = (conv_info.get("payload") or conv_info).get("meta", {})
                        phone_number = c_meta.get("sender", {}).get("phone_number")
                        if not phone_number:
                            c_id2 = c_meta.get("sender", {}).get("id") or (conv_info.get("payload") or conv_info).get("contact_inbox", {}).get("contact_id")
                            if c_id2:
                                c_info2 = await chatwoot_service._request("GET", f"contacts/{c_id2}", account_id=account_id)
                                phone_number = extract_phone_from_contact_info(c_info2)
                except Exception as e:
                    logger.error(f"[ROTEAMENTO MENSAGEM] Erro ao buscar detalhes da conversa #{conversation_id}: {e}")

            logger.warning(f"[ROTEAMENTO DEBUG] Mensagem '{content}' recebida na Conta {account_id} | Phone extraído: {phone_number}")

            if phone_number:
                content_clean_test = (content or "").strip().lower()
                if content_clean_test in ("depto fiscal", "depto pessoal", "depto societario", "depto contabil", "diretoria", "diretoria / outros", "diretoria / outros assuntos"):
                    logger.info(f"[ROUTER BOT] Ignorando mensagem de eco de botão de modelo: '{content}'")
                    return

                # Se a mensagem JÁ chegou em uma conta de área (Contas 2 a 6), garantir que a conversa está ABERTA e encerrar processamento
                if account_id != settings.CHATWOOT_ACCOUNT_ID:
                    logger.info(f"[ROTEAMENTO DEPARTAMENTO] Mensagem recebida diretamente na Conta {account_id}. Garantindo status 'open' na conversa {conversation_id}.")
                    if conversation_id:
                        await chatwoot_service.toggle_conversation_status(conversation_id, status="open", account_id=account_id)
                        await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"], account_id=account_id)
                    return

                # Se a mensagem chegou na Conta 1 (Principal), verificar se o cliente possui atendimento (qualquer status) em algum departamento
                department_accounts = [acc for acc in settings.CHATWOOT_AREA_ACCOUNTS.values() if acc != settings.CHATWOOT_ACCOUNT_ID]
                logger.info(f"[ROTEAMENTO CHECK] Procurando conversa no departamento para phone={phone_number} (veio na Conta 1) nos departamentos: {department_accounts}")
                
                for dept_acc in department_accounts:
                    try:
                        # 1. Busca direta da conversa do cliente no departamento por telefone
                        d_conv_id = await chatwoot_service.find_conversation_by_phone(phone_number, dept_acc)
                        
                        # Fallback: Se não encontrou por contato, varrer payload de conversas da área
                        if not d_conv_id:
                            dept_convs_all = await chatwoot_service._request("GET", "conversations?status=all", account_id=dept_acc)
                            payload_convs = extract_conversations_payload(dept_convs_all)
                            for d_conv in payload_convs:
                                if not isinstance(d_conv, dict):
                                    continue
                                d_sender_phone = extract_phone_from_conversation(d_conv)
                                if not d_sender_phone:
                                    d_c_id = d_conv.get("meta", {}).get("sender", {}).get("id") or d_conv.get("contact_inbox", {}).get("contact_id")
                                    if d_c_id:
                                        try:
                                            d_c_info = await chatwoot_service._request("GET", f"contacts/{d_c_id}", account_id=dept_acc)
                                            if d_c_info:
                                                d_sender_phone = extract_phone_from_contact_info(d_c_info)
                                        except Exception:
                                            pass
                                if d_sender_phone and _phones_match(d_sender_phone, phone_number):
                                    d_conv_id = d_conv.get("id")
                                    break

                        if d_conv_id:
                            logger.info(f"[ROTEAMENTO REABERTURA SUCESSO] Encaminhando '{content}' da Conta 1 -> Conta {dept_acc} (Conversa #{d_conv_id})")
                            
                            # Descobrir a chave da área pelo ID da conta
                            dept_area_key = "DIRETORIA"
                            for k, v in settings.CHATWOOT_AREA_ACCOUNTS.items():
                                if v == dept_acc:
                                    dept_area_key = k
                                    break
                            
                            dept_inbox_phone = settings.CHATWOOT_AREA_INBOX_PHONES.get(dept_area_key, "+553433186219")
                            customer_name = payload.get('sender', {}).get('name') or "Cliente WhatsApp"
                            msg_content = content
                            
                            attachments_list = payload.get("attachments") or conversation.get("attachments") or []
                            att_urls = []
                            for att in attachments_list:
                                if isinstance(att, dict):
                                    url = att.get("data_url") or att.get("file_url") or att.get("thumb_url") or att.get("url") or ""
                                    if url:
                                        if url.startswith("/"):
                                            url = f"{settings.CHATWOOT_BASE_URL.rstrip('/')}{url}"
                                        elif "chatwoot-server-us" in url or "localhost" in url or "127.0.0.1" in url:
                                            url = re.sub(r"https?://[^/]+", settings.CHATWOOT_BASE_URL.rstrip('/'), url)
                                        elif url.startswith("http://"):
                                            url = url.replace("http://", "https://", 1)
                                        att_urls.append(url)

                            if att_urls:
                                links_str = "\n".join([f"🔗 {u}" for u in att_urls])
                                if not msg_content:
                                    msg_content = f"📎 [Arquivo / Foto enviada pelo cliente]:\n{links_str}"
                                else:
                                    msg_content = f"{msg_content}\n\n📎 [Anexo enviado pelo cliente]:\n{links_str}"
                            elif not msg_content and payload.get("attachments"):
                                msg_content = "📎 [Arquivo / Foto enviada pelo cliente]"
                            
                            # Injetar a mensagem nativa de WhatsApp no inbox da conta de destino para ativar a janela de 24h (can_reply: True)
                            await chatwoot_service.inject_incoming_whatsapp_message(
                                inbox_phone_number=dept_inbox_phone,
                                customer_phone=phone_number,
                                customer_name=customer_name,
                                content=msg_content or "Atendimento iniciado / Mensagem do cliente"
                            )
                            
                            # Garantir que a conversa no departamento fique em status 'open' e rotulada proativa
                            await chatwoot_service.toggle_conversation_status(d_conv_id, status="open", account_id=dept_acc)
                            await chatwoot_service.add_conversation_labels(d_conv_id, ["sistema", "proativo"], account_id=dept_acc)
                            
                            # Manter a conversa na Conta 1 (Principal) ABERTA com agente atribuído e etiquetas proativo/sistema
                            # Isso DESATIVA o Agent Bot (Typebot) no Chatwoot para novas respostas do cliente
                            if conversation_id:
                                await chatwoot_service.toggle_conversation_status(conversation_id, status="open", account_id=settings.CHATWOOT_ACCOUNT_ID)
                                await chatwoot_service.assign_to_default_agent(conversation_id, account_id=settings.CHATWOOT_ACCOUNT_ID)
                                await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"], account_id=settings.CHATWOOT_ACCOUNT_ID)
                            return
                    except Exception as e:
                        logger.error(f"[ROTEAMENTO MENSAGEM ERRO] Erro ao verificar conta #{dept_acc}: {e}")

            # Se for a conta principal (Account ID 1 ou Diretoria Account ID 2), verificar se a conversa é proativa antes de passar ao Typebot
            diretoria_account_id = settings.CHATWOOT_AREA_ACCOUNTS.get("DIRETORIA", 2)
            if account_id in (settings.CHATWOOT_ACCOUNT_ID, diretoria_account_id):
                labels = conversation.get("labels") or []
                
                # 1. Se a conversa já possui etiquetas proativo/sistema ou status 'open', bloquear Typebot e garantir etiquetas/status
                conv_status = conversation.get("status")
                if "proativo" in labels or "sistema" in labels or conv_status == "open":
                    logger.info(f"[ROUTER BOT] Conversa {conversation_id} possui etiquetas proativo/sistema ou status 'open'. Ignorando Typebot e abrindo a conversa.")
                    await chatwoot_service.toggle_conversation_status(conversation_id, status="open", account_id=account_id)
                    await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"], account_id=account_id)
                    if not conversation.get("assignee_id"):
                        await chatwoot_service.assign_to_default_agent(conversation_id, account_id=account_id)
                    return

                # 2. Se não tem etiquetas, verificar no histórico se a conversa foi iniciada por mensagem de saída/template do atendente
                is_proactive = False
                try:
                    history = await chatwoot_service.get_conversation_messages(conversation_id, account_id=account_id)
                    if history:
                        messages_list = history if isinstance(history, list) else history.get("payload", [])
                        if isinstance(messages_list, list) and messages_list:
                            sorted_msgs = sorted(messages_list, key=lambda m: m.get("id", 0))
                            for m in sorted_msgs:
                                m_type = m.get("message_type")
                                if m_type in (1, 3, "outgoing", "template"):
                                    is_proactive = True
                                    break
                except Exception as e:
                    logger.error(f"[CHECK HISTORICO ERRO] Erro ao buscar mensagens da conversa {conversation_id}: {e}")

                content_clean_test = (content or "").strip().lower()
                is_acceptance = content_clean_test in ("ok", "ok!", "sim", "confirmado", "pode ser", "aceito", "certo", "beleza")

                if is_proactive or is_acceptance:
                    logger.info(f"[CHATWOOT BYPASS] Conversa {conversation_id} é proativa ou recebeu aceitação ('{content}'). Atribuindo agente, desativando Typebot e abrindo a conversa.")
                    await chatwoot_service.toggle_conversation_status(conversation_id, status="open", account_id=account_id)
                    await chatwoot_service.assign_to_default_agent(conversation_id, account_id=account_id)
                    await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"], account_id=account_id)
                    return

                # 3. Se o texto for apenas eco de botão do Typebot/modelo, ignorar
                if content_clean_test in ("depto fiscal", "depto pessoal", "depto societario", "depto contabil", "diretoria / outros"):
                    logger.info(f"[ROUTER BOT] Ignorando mensagem de eco de botão de modelo: '{content}'")
                    return

                logger.info(f"[ROUTER BOT] Mensagem recebida na conta principal de novo atendimento. Typebot gerencia o fluxo inicial para a conversa {conversation_id}.")
                return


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

