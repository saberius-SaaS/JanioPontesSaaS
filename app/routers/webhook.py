from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
import logging
import json

from app.database import get_db
from app.core.chatwoot_service import chatwoot_service, _phones_match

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

            # 4. Resolver conversa antiga na conta de origem
            if current_account_id and old_conv_id:
                await chatwoot_service.toggle_conversation_status(old_conv_id, status="resolved", account_id=current_account_id)
                
            logger.info(f"[TRANSFERÊNCIA SUCESSO] Conversa {new_conv_id} aberta na Conta {meta_account_id} ({target_area}) com histórico anexado.")
        else:
            logger.error(f"[TRANSFERÊNCIA ERRO] Falha ao criar conversa na conta {meta_account_id}")
    else:
        logger.error(f"[TRANSFERÊNCIA ERRO] Falha ao criar/obter contato na conta {meta_account_id}")


from app.services.router_bot import classificar_mensagem_cliente, MENU_TEXT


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


async def processar_evento_chatwoot(payload: dict):
    """Processa o evento em background para liberar o webhook imediatamente"""
    event_type = payload.get("event")
    
    # Sincronização em tempo real de contatos
    if event_type in ("contact_created", "contact_updated"):
        await sincronizar_contato_entre_contas(payload)

    # Verificação de transferência por etiquetas
    if event_type in ("conversation_updated", "message_created"):
        await processar_transferencia_entre_contas(payload)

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

            if not assignee_id and is_user and sender_id:
                logger.info(f"[CHATWOOT PROATIVO] Agente {sender.get('name')} iniciou a conversa {conversation_id}. Atribuindo a ele preventivamente.")
                await chatwoot_service.assign_to_agent_id(conversation_id, sender_id)
                await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"])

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
                        c_data = c_info.get("payload", c_info)
                        phone_number = c_data.get("phone_number")
                except Exception as e:
                    logger.error(f"[ROTEAMENTO MENSAGEM] Erro ao buscar telefone do contato #{c_id}: {e}")

            # Fallback 2: Buscar detalhes da própria conversa via API se telefone continuar ausente
            if not phone_number and conversation_id:
                try:
                    conv_info = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
                    if conv_info:
                        c_meta = (conv_info.get("payload") or conv_info).get("meta", {})
                        phone_number = c_meta.get("sender", {}).get("phone_number")
                        if not phone_number and c_meta.get("sender", {}).get("id"):
                            c_id2 = c_meta.get("sender", {}).get("id")
                            c_info2 = await chatwoot_service._request("GET", f"contacts/{c_id2}", account_id=account_id)
                            if c_info2:
                                phone_number = (c_info2.get("payload") or c_info2).get("phone_number")
                except Exception as e:
                    logger.error(f"[ROTEAMENTO MENSAGEM] Erro ao buscar detalhes da conversa #{conversation_id}: {e}")

            logger.warning(f"[ROTEAMENTO DEBUG] Mensagem '{content}' recebida na Conta {account_id} | Phone extraído: {phone_number}")

            if phone_number:
                # Procurar conversa aberta em todas as outras contas (incluindo Conta 1 e contas de área)
                all_accounts = list(set([settings.CHATWOOT_ACCOUNT_ID] + list(settings.CHATWOOT_AREA_ACCOUNTS.values())))
                other_accounts = [acc for acc in all_accounts if acc != account_id]
                logger.warning(f"[ROTEAMENTO CHECK] Procurando conversa ativa para phone={phone_number} (veio na Conta {account_id}) em outras contas: {other_accounts}")
                
                for dept_acc in other_accounts:
                    try:
                        dept_convs = await chatwoot_service._request("GET", "conversations?status=all", account_id=dept_acc)
                        if dept_convs and "data" in dept_convs and dept_convs["data"].get("payload"):
                            for d_conv in dept_convs["data"]["payload"]:
                                d_status = d_conv.get("status")
                                if d_status not in ("open", "pending", "bot"):
                                    continue

                                d_sender_phone = d_conv.get("meta", {}).get("sender", {}).get("phone_number")
                                if not d_sender_phone:
                                    d_c_id = d_conv.get("meta", {}).get("sender", {}).get("id") or d_conv.get("contact_inbox", {}).get("contact_id")
                                    if d_c_id:
                                        try:
                                            d_c_info = await chatwoot_service._request("GET", f"contacts/{d_c_id}", account_id=dept_acc)
                                            if d_c_info:
                                                d_sender_phone = (d_c_info.get("payload") or d_c_info).get("phone_number")
                                        except Exception:
                                            pass

                                logger.warning(f"[ROTEAMENTO CHECK] Conta {dept_acc} | Conv #{d_conv.get('id')} | Status {d_status} | Phone {d_sender_phone} vs {phone_number}")

                                if d_sender_phone and _phones_match(d_sender_phone, phone_number):
                                    d_conv_id = d_conv.get("id")
                                    logger.warning(f"[ROTEAMENTO MENSAGEM SUCESSO] Encaminhando '{content}' da Conta {account_id} -> Conta {dept_acc} (Conversa #{d_conv_id})")
                                    await chatwoot_service._request(
                                        method="POST",
                                        endpoint=f"conversations/{d_conv_id}/messages",
                                        data={
                                            "content": f"💬 [{payload.get('sender', {}).get('name', 'Cliente')}]: {content}",
                                            "message_type": "outgoing",
                                            "private": False
                                        },
                                        account_id=dept_acc
                                    )
                                    # Resolver a conversa duplicada criada na conta de origem/principal
                                    if conversation_id:
                                        await chatwoot_service.toggle_conversation_status(conversation_id, status="resolved", account_id=account_id)
                                    return
                    except Exception as e:
                        logger.error(f"[ROTEAMENTO MENSAGEM ERRO] Erro ao verificar conta #{dept_acc}: {e}")

            # Se for a conta principal (Account ID 1 ou Diretoria Account ID 2), aplicar Roteamento Automático
            diretoria_account_id = settings.CHATWOOT_AREA_ACCOUNTS.get("DIRETORIA", 2)
            if account_id in (settings.CHATWOOT_ACCOUNT_ID, diretoria_account_id):
                # Verificar se a conversa já tem etiquetas de desativação do bot (sistema, proativo)
                labels = conversation.get("labels") or []
                if "proativo" not in labels and "sistema" not in labels:
                    # Se o texto for apenas 'Depto Fiscal', 'Depto Pessoal' etc., ignorar pois é eco/confirmação do fluxo inicial do Typebot
                    content_clean_test = (content or "").strip().lower()
                    if content_clean_test in ("depto fiscal", "depto pessoal", "depto societario", "depto contabil", "diretoria / outros"):
                        logger.info(f"[ROUTER BOT] Ignorando mensagem de eco de botão de modelo: '{content}'")
                        return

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

