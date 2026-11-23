import logging
from typing import Optional, Dict, Any, Tuple
from app.core.config import settings
from app.core.chatwoot_service import (
    chatwoot_service,
    extract_phone_from_contact_info
)
from .lifecycle import lifecycle_service

logger = logging.getLogger(__name__)

# Mapeamento oficial de atalhos rápidos do chat -> (tag, nome_area)
ATALHOS_TRANSFERENCIA: Dict[str, Tuple[str, str]] = {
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


class CommandService:
    """
    Serviço especializado no processamento de comandos rápidos de atendentes (#f, #p, etc.)
    e execução de transferências de conversas entre contas setoriais do Chatwoot.
    """

    async def verificar_e_executar_atalho_chat(self, payload: dict) -> bool:
        """
        Verifica se a mensagem enviada por um atendente é um atalho de transferência (#f, #fiscal, etc.).
        Se for, envia mensagem pública amigável ao cliente e aciona a transferência departamental.
        """
        message_type = payload.get("message_type")
        content = (payload.get("content") or "").strip().lower()
        sender = payload.get("sender") or {}
        conversation = payload.get("conversation") or {}
        conversation_id = conversation.get("id")
        account_id = payload.get("account", {}).get("id") or conversation.get("account_id")

        if message_type not in ("outgoing", "template") or not conversation_id:
            return False

        is_user = sender.get("type") in ("user", "User") if isinstance(sender, dict) else False
        if isinstance(sender, dict) and not is_user and "email" in sender and "role" in sender:
            is_user = True

        if not is_user:
            return False

        # Verificar se é comando de sanitização de conversa (!sanitizar)
        if await self.verificar_e_executar_sanitizacao_chat(payload):
            return True

        if content not in ATALHOS_TRANSFERENCIA:
            return False

        tag, nome_area = ATALHOS_TRANSFERENCIA[content]
        logger.info(f"[COMMAND] Atalho '{content}' detectado na conversa #{conversation_id} (Conta {account_id}). Transferindo para {nome_area}...")

        # 1. Enviar mensagem de aviso ao cliente
        await chatwoot_service._request(
            method="POST",
            endpoint=f"conversations/{conversation_id}/messages",
            data={
                "content": f"Aguarde um instante, estou transferindo o seu atendimento para o setor {nome_area}.",
                "message_type": "outgoing",
                "private": False
            },
            account_id=account_id
        )

        # 2. Adicionar etiqueta de transferência
        await chatwoot_service.add_conversation_labels(conversation_id, [tag], account_id=account_id)

        # 3. Montar payload e executar transferência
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

        await self.processar_transferencia_por_etiqueta(payload_mock)
        return True

    async def processar_transferencia_por_etiqueta(self, payload: dict) -> bool:
        """
        Executa a transferência da conversa quando identificada a etiqueta 'transferir_[area]'.
        Cria/obtém o contato e a conversa na conta de destino, anexa o histórico em Nota Privada,
        injeta no Meta Webhook (janela 24h) e resolve a conversa na conta de origem.
        """
        conversation = payload.get("conversation", {})
        labels = conversation.get("labels", []) or payload.get("labels", [])

        target_area = None
        for label in labels:
            if isinstance(label, str) and label.startswith("transferir_"):
                target_area = label.replace("transferir_", "").upper().strip()
                break

        if not target_area or target_area not in settings.CHATWOOT_AREA_ACCOUNTS:
            return False

        meta_account_id = settings.CHATWOOT_AREA_ACCOUNTS[target_area]
        meta_inbox_id = settings.CHATWOOT_AREA_INBOXES[target_area]
        current_account_id = payload.get("account", {}).get("id") or conversation.get("account_id")

        if current_account_id == meta_account_id:
            logger.info("[COMMAND] Conversa já está na conta de destino. Ignorando transferência repetida.")
            return False

        meta_contact = conversation.get("meta", {}).get("sender", {}) or payload.get("sender", {})
        phone_number = meta_contact.get("phone_number")
        contact_name = meta_contact.get("name", "Cliente WhatsApp")
        contact_email = meta_contact.get("email")

        # Fallback de busca de telefone via API
        if not phone_number and (meta_contact.get("id") or conversation.get("contact_inbox", {}).get("contact_id")):
            c_id = meta_contact.get("id") or conversation.get("contact_inbox", {}).get("contact_id")
            contact_info = await chatwoot_service._request("GET", f"contacts/{c_id}", account_id=current_account_id)
            if contact_info:
                contact_data = contact_info.get("payload", contact_info)
                phone_number = extract_phone_from_contact_info(contact_data)
                contact_name = contact_data.get("name") or contact_name
                contact_email = contact_data.get("email") or contact_email

        if not phone_number:
            logger.warning(f"[COMMAND ERRO] Impossível transferir conversa #{conversation.get('id')}: telefone ausente.")
            return False

        logger.info(f"[COMMAND] Transferindo {phone_number} para a área {target_area} (Conta {meta_account_id})...")

        # 1. Obter ou criar contato na nova conta
        new_contact_id = await chatwoot_service.get_or_create_contact(
            name=contact_name,
            email=contact_email,
            phone_number=phone_number,
            account_id=meta_account_id,
            inbox_id=meta_inbox_id
        )
        if not new_contact_id:
            return False

        # 2. Criar/obter conversa na conta de destino
        new_conv_id = await chatwoot_service.get_or_create_conversation(
            contact_id=new_contact_id,
            account_id=meta_account_id,
            inbox_id=meta_inbox_id
        )
        if not new_conv_id:
            return False

        # 3. Buscar histórico recente e notas privadas da conversa de origem para anexar como Nota Privada de transferência
        old_conv_id = conversation.get("id")
        historico_texto = ""
        notas_privadas_texto = ""
        if old_conv_id and current_account_id:
            history_resp = await chatwoot_service.get_conversation_messages(old_conv_id, account_id=current_account_id)
            if history_resp:
                messages_list = history_resp if isinstance(history_resp, list) else history_resp.get("payload", [])
                if isinstance(messages_list, list) and messages_list:
                    sorted_msgs = sorted(messages_list, key=lambda m: m.get("id", 0))
                    linhas_privadas = []
                    linhas_publicas = []
                    for msg in sorted_msgs:
                        m_content = (msg.get("content") or "").strip()
                        if not m_content or m_content.startswith("#"):
                            continue
                        sender_info = msg.get("sender", {})
                        nome_remetente = sender_info.get("name") or ("Cliente" if msg.get("message_type") in ("incoming", 0) else "Atendente")

                        if msg.get("private"):
                            # Ignora cabeçalhos repetidos de transferências prévias se houver
                            if "Atendimento transferido" in m_content and "NOTAS PRIVADAS" in m_content:
                                continue
                            linhas_privadas.append(f"🔒 [{nome_remetente}]: {m_content}")
                        else:
                            linhas_publicas.append(f"• [{nome_remetente}]: {m_content}")

                    if linhas_privadas:
                        notas_privadas_texto = "\n" + "\n".join(linhas_privadas)
                    if linhas_publicas:
                        historico_texto = "\n" + "\n".join(linhas_publicas[-10:])

        MAPA_ID_AREAS = {v: k.capitalize() for k, v in settings.CHATWOOT_AREA_ACCOUNTS.items()}
        NOMES_EXIBICAO = {
            "Diretoria": "Diretoria", "Societario": "Societário",
            "Pessoal": "Pessoal", "Fiscal": "Fiscal", "Contabil": "Contábil"
        }
        nome_area_origem = NOMES_EXIBICAO.get(MAPA_ID_AREAS.get(current_account_id, "Diretoria"), "Diretoria")
        nome_area_destino = NOMES_EXIBICAO.get(target_area.capitalize(), target_area.capitalize())

        conteudo_nota = f"🔄 [Atendimento Transferido] - Conversa transferida de {nome_area_origem} para {nome_area_destino}."
        if notas_privadas_texto:
            conteudo_nota += f"\n\n🔒 **NOTAS PRIVADAS DA EQUIPE ANTERIOR ({nome_area_origem}):**{notas_privadas_texto}"
        if historico_texto:
            conteudo_nota += f"\n\n💬 **Histórico Recente de Mensagens:**{historico_texto}"

        await chatwoot_service._request(
            method="POST",
            endpoint=f"conversations/{new_conv_id}/messages",
            data={"content": conteudo_nota, "message_type": "outgoing", "private": True},
            account_id=meta_account_id
        )

        # 4. Garantir que a nova conversa está ABERTA e rotulada ANTES da injeção
        await lifecycle_service.garantir_conversa_aberta(new_conv_id, account_id=meta_account_id, phone_number=phone_number)

        # 5. Injetar no Meta Webhook para ativar janela 24h na conta de destino
        target_inbox_phone = settings.CHATWOOT_AREA_INBOX_PHONES.get(target_area, "+553433186219")
        msg_transferencia = f"Atendimento transferido de {nome_area_origem} para o setor {nome_area_destino}."
        await chatwoot_service.inject_incoming_whatsapp_message(
            inbox_phone_number=target_inbox_phone,
            customer_phone=phone_number,
            customer_name=contact_name,
            content=msg_transferencia
        )

        # 6. Reconfirmar que a nova conversa é a ÚNICA aberta na conta de destino
        await lifecycle_service.garantir_conversa_aberta(new_conv_id, account_id=meta_account_id, phone_number=phone_number)
        chatwoot_service.registrar_ativo_departamento(phone_number, meta_account_id, new_conv_id)

        # 7. Encerrar conversa na conta de origem e limpar etiquetas
        if current_account_id and old_conv_id:
            await chatwoot_service.toggle_conversation_status(old_conv_id, status="resolved", account_id=current_account_id)
            await chatwoot_service.add_conversation_labels(old_conv_id, [], account_id=current_account_id)

        # 8. Encerrar preventivamente qualquer conversa residual aberta deste contato nos outros departamentos
        other_departments = [
            acc for acc in settings.CHATWOOT_AREA_ACCOUNTS.values()
            if acc not in (meta_account_id, settings.CHATWOOT_ACCOUNT_ID)
        ]
        for other_acc in other_departments:
            try:
                await chatwoot_service.resolve_other_conversations_for_phone(
                    phone_number=phone_number,
                    keep_conversation_id=0,
                    account_id=other_acc
                )
            except Exception as e:
                logger.warning(f"[COMMAND] Aviso ao limpar outras contas (#{other_acc}) na transferência: {e}")

        logger.info(f"[COMMAND SUCESSO] Conversa #{new_conv_id} aberta na Conta {meta_account_id} ({target_area}).")
        return True

    async def verificar_e_executar_sanitizacao_chat(self, payload: dict) -> bool:
        """
        Verifica se a mensagem enviada por um atendente/admin corresponde ao comando '!sanitizar'.
        Se for e o remetente for admin, executa a higienização completa da conversa.
        """
        content = (payload.get("content") or "").strip()
        from app.services.central_atendimento.sanitizer import (
            parse_sanitizar_command,
            is_admin_email,
            conversation_sanitizer
        )
        cmd_info = parse_sanitizar_command(content)
        if not cmd_info:
            return False

        sender = payload.get("sender") or {}
        sender_email = sender.get("email") if isinstance(sender, dict) else None
        if not is_admin_email(sender_email):
            logger.warning(f"[COMMAND SANITIZER] Tentativa de comando !sanitizar por usuário não-admin ({sender_email}).")
            return False

        conversation = payload.get("conversation") or {}
        conversation_id = conversation.get("id")
        account_id = payload.get("account", {}).get("id") or conversation.get("account_id")
        if not conversation_id or not account_id:
            return False

        admin_nome = sender.get("name") or "Administrador"
        target_phone = cmd_info.get("target_phone")
        target_area = cmd_info.get("target_area")

        if target_phone:
            logger.info(f"[COMMAND SANITIZER] Sanitização de telefone {target_phone} acionada por {admin_nome} ({sender_email}).")
            await conversation_sanitizer.sanitizar_por_telefone(
                phone_number=target_phone,
                admin_nome=admin_nome,
                target_area=target_area
            )
            return True

        logger.info(f"[COMMAND SANITIZER] Comando !sanitizar acionado por {admin_nome} ({sender_email}) na conversa #{conversation_id}.")
        await conversation_sanitizer.sanitizar(
            account_id=account_id,
            conversation_id=conversation_id,
            admin_nome=admin_nome
        )
        return True


command_service = CommandService()
