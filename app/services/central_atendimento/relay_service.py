import re
import asyncio
import logging
from typing import Optional
from app.core.config import settings
from app.core.chatwoot_service import (
    chatwoot_service,
    _phones_match,
    extract_conversations_payload,
    extract_phone_from_contact_info,
    extract_phone_from_conversation
)
from .lifecycle import lifecycle_service

logger = logging.getLogger(__name__)


class MessageRelayService:
    """
    Serviço central de roteamento inteligente e relay de mensagens entre a Conta 1 (Principal)
    e as Contas Setoriais (Contas 2 a 6) do Chatwoot.
    """

    _processed_relayed_messages: dict = {}

    async def sincronizar_contato_entre_contas(self, payload: dict):
        """
        Sincroniza contatos criados ou atualizados entre a Conta Principal e as contas setoriais.
        """
        account_id = payload.get("account", {}).get("id") or payload.get("account_id")
        name = payload.get("name")
        email = payload.get("email")
        phone = payload.get("phone_number")

        if not name and not phone and not email:
            return

        all_accounts = list(set([settings.CHATWOOT_ACCOUNT_ID] + list(settings.CHATWOOT_AREA_ACCOUNTS.values())))
        target_accounts = [acc for acc in all_accounts if acc != account_id]

        for target_acc in target_accounts:
            try:
                await chatwoot_service.get_or_create_contact(
                    name=name or "Contato Sem Nome",
                    email=email or "",
                    phone_number=phone,
                    account_id=target_acc
                )
            except Exception as e:
                logger.error(f"[RELAY SYNC ERRO] Falha ao replicar contato para Conta #{target_acc}: {e}")

    async def processar_mensagem_incoming(self, payload: dict) -> bool:
        """
        Processa mensagens recebidas de clientes (incoming WhatsApp), executando o roteamento
        correto entre a Conta 1 e as contas de departamento com injeção Meta Webhook.
        """
        content = payload.get("content")
        sender = payload.get("sender") or {}
        conversation = payload.get("conversation") or {}
        conversation_id = conversation.get("id")
        account_id = payload.get("account", {}).get("id") or conversation.get("account_id")

        if not conversation_id:
            return False

        msg_id = payload.get("id")
        has_attachments = bool(payload.get("attachments") or conversation.get("attachments"))

        # Deduplicação inteligente para evitar envio duplicado caso message_created e message_updated disparem
        if msg_id and msg_id in self._processed_relayed_messages:
            prev_had_attachments = self._processed_relayed_messages[msg_id]
            if prev_had_attachments or not has_attachments:
                logger.info(f"[RELAY DEDUP] Mensagem #{msg_id} já processada (anexos={prev_had_attachments}). Ignorando reenvio.")
                return True

        logger.info(f"[RELAY] Processando mensagem de {sender.get('name')}: '{content}' na conversa #{conversation_id} (Conta {account_id})")

        phone_number = sender.get("phone_number") or conversation.get("meta", {}).get("sender", {}).get("phone_number")

        # Fallback 1: Buscar telefone do contato via API se ausente no payload
        if not phone_number and (sender.get("id") or conversation.get("contact_inbox", {}).get("contact_id")):
            c_id = sender.get("id") or conversation.get("contact_inbox", {}).get("contact_id")
            try:
                c_info = await chatwoot_service._request("GET", f"contacts/{c_id}", account_id=account_id)
                if c_info:
                    phone_number = extract_phone_from_contact_info(c_info)
            except Exception as e:
                logger.error(f"[RELAY ERRO] Erro ao buscar telefone do contato #{c_id}: {e}")

        # Fallback 2: Buscar detalhes da conversa via API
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
                logger.error(f"[RELAY ERRO] Erro ao buscar detalhes da conversa #{conversation_id}: {e}")

        if not phone_number:
            logger.warning(f"[RELAY AVISO] Telefone não identificado para a conversa #{conversation_id}.")
            return False

        content_clean_test = (content or "").strip().lower()
        content_sem_acento = (
            content_clean_test
            .replace("á", "a").replace("à", "a").replace("ã", "a")
            .replace("é", "e").replace("ê", "e")
            .replace("í", "i")
            .replace("ó", "o").replace("ô", "o").replace("õ", "o")
            .replace("ú", "u")
        )
        OPCOES_MENU_TRIAGEM = (
            "1", "2", "3", "4", "5",
            "depto fiscal", "setor fiscal", "fiscal",
            "depto pessoal", "setor pessoal", "pessoal", "dp", "rh",
            "depto societario", "setor societario", "societario",
            "depto contabil", "setor contabil", "contabil", "contabilidade",
            "diretoria", "outros", "outros assuntos", "diretoria / outros", "diretoria / outros assuntos"
        )
        if content_sem_acento in OPCOES_MENU_TRIAGEM:
            logger.info(f"[RELAY] Ignorando escolha de menu de triagem / botão do bot: '{content}'")
            return True

        # 1. Se a mensagem já chegou em uma conta de departamento (Contas 2 a 6):
        if account_id != settings.CHATWOOT_ACCOUNT_ID:
            logger.info(f"[RELAY DEPARTAMENTO] Mensagem recebida diretamente na Conta {account_id}. Garantindo status 'open' na conversa #{conversation_id}.")
            await lifecycle_service.garantir_conversa_aberta(conversation_id, account_id=account_id)
            if phone_number:
                chatwoot_service.registrar_ativo_departamento(phone_number, account_id, conversation_id)
                await lifecycle_service.travar_bot_conta_principal(phone_number)
            if msg_id:
                self._processed_relayed_messages[msg_id] = has_attachments
            return True


        # 2. Se a mensagem chegou na Conta 1 (Principal):
        department_accounts = [acc for acc in settings.CHATWOOT_AREA_ACCOUNTS.values() if acc != settings.CHATWOOT_ACCOUNT_ID]

        active_target_acc = None
        active_target_conv_id = None
        open_candidates = []

        # Prioridade 0: Consultar cache em memória para roteamento instantâneo
        cached_dept = chatwoot_service.obter_ativo_departamento(phone_number)
        if cached_dept:
            c_acc = cached_dept.get("account_id")
            c_conv = cached_dept.get("conversation_id")
            if c_acc and c_conv:
                try:
                    conv_info = await chatwoot_service._request("GET", f"conversations/{c_conv}", account_id=c_acc)
                    c_dict = conv_info.get("payload", conv_info) if isinstance(conv_info, dict) else {}
                    if c_dict and c_dict.get("status") in ("open", "pending", "bot"):
                        active_target_acc = c_acc
                        active_target_conv_id = c_conv
                        logger.info(f"[RELAY CACHE SUCESSO] Roteamento direto via cache para Conta #{c_acc} (Conversa #{c_conv}).")
                except Exception as e:
                    logger.warning(f"[RELAY CACHE] Falha ao verificar conversa #{c_conv} na conta {c_acc}: {e}")

        # Prioridade 1: Buscar departamentos com conversas ABERTAS ou PENDENTES em PARALELO (Zero latência sequencial)
        if not active_target_conv_id:
            async def _check_dept(dept_acc: int):
                try:
                    open_conv_id = await chatwoot_service.find_conversation_by_phone(phone_number, dept_acc, only_open=True)
                    if open_conv_id:
                        conv_info = await chatwoot_service._request("GET", f"conversations/{open_conv_id}", account_id=dept_acc)
                        c_dict = conv_info.get("payload", conv_info) if isinstance(conv_info, dict) else {}
                        activity_time = c_dict.get("last_activity_at") or c_dict.get("timestamp") or open_conv_id
                        return {
                            "account_id": dept_acc,
                            "conversation_id": open_conv_id,
                            "activity_time": activity_time
                        }
                except Exception as e:
                    logger.error(f"[RELAY ERRO] Falha ao verificar conversa ativa no depto #{dept_acc}: {e}")
                return None

            dept_results = await asyncio.gather(*[_check_dept(acc) for acc in department_accounts], return_exceptions=True)
            for res in dept_results:
                if isinstance(res, dict) and res.get("account_id") and res.get("conversation_id"):
                    open_candidates.append(res)

            if open_candidates:
                # Ordenar candidatos abertos pelo timestamp mais recente
                open_candidates.sort(key=lambda x: x["activity_time"], reverse=True)
                active_target_acc = open_candidates[0]["account_id"]
                active_target_conv_id = open_candidates[0]["conversation_id"]

                # Registrar no cache para as próximas mensagens em lote
                chatwoot_service.registrar_ativo_departamento(phone_number, active_target_acc, active_target_conv_id)

                # Encerrar conversas remanescentes em departamentos secundários para garantir unicidade
                for leftover in open_candidates[1:]:
                    l_acc = leftover["account_id"]
                    l_conv = leftover["conversation_id"]
                    try:
                        logger.info(f"[RELAY UNICIDADE] Encerrando conversa residual #{l_conv} no depto #{l_acc} em favor da ativa #{active_target_conv_id} no depto #{active_target_acc}.")
                        await chatwoot_service.toggle_conversation_status(l_conv, status="resolved", account_id=l_acc)
                        await chatwoot_service.add_conversation_labels(l_conv, [], account_id=l_acc)
                    except Exception as e:
                        logger.warning(f"[RELAY UNICIDADE] Erro ao encerrar residual #{l_conv} no depto #{l_acc}: {e}")

        # Prioridade 1.5: Auto-Cura / Reabertura de Atendimentos Recentes (< 24h)
        if not active_target_conv_id:
            async def _check_recent_dept(dept_acc: int):
                try:
                    recent = await chatwoot_service.find_latest_conversation_by_phone(
                        phone_number, dept_acc, max_age_seconds=86400
                    )
                    if recent and recent.get("is_recent"):
                        return {
                            "account_id": dept_acc,
                            "conversation_id": recent["id"],
                            "activity_time": recent.get("activity_time", 0),
                            "status": recent.get("status")
                        }
                except Exception as e:
                    logger.error(f"[RELAY ERRO] Falha ao verificar conversa recente no depto #{dept_acc}: {e}")
                return None

            recent_results = await asyncio.gather(*[_check_recent_dept(acc) for acc in department_accounts], return_exceptions=True)
            recent_candidates = [r for r in recent_results if isinstance(r, dict) and r.get("conversation_id")]
            if recent_candidates:
                recent_candidates.sort(key=lambda x: x["activity_time"], reverse=True)
                target = recent_candidates[0]
                active_target_acc = target["account_id"]
                active_target_conv_id = target["conversation_id"]
                logger.info(
                    f"[RELAY AUTO-REOPEN] Cliente {phone_number} possui atendimento recente (#{active_target_conv_id}) "
                    f"no depto #{active_target_acc} (status: {target.get('status')}). Reabrindo automaticamente (<24h)."
                )
                chatwoot_service.registrar_ativo_departamento(phone_number, active_target_acc, active_target_conv_id)

        if active_target_conv_id and active_target_acc:
            dept_acc = active_target_acc
            d_conv_id = active_target_conv_id
            try:
                logger.info(f"[RELAY ENCAMINHAMENTO] Encaminhando '{content}' da Conta 1 -> Conta {dept_acc} (Conversa #{d_conv_id})")

                dept_area_key = "DIRETORIA"
                for k, v in settings.CHATWOOT_AREA_ACCOUNTS.items():
                    if v == dept_acc:
                        dept_area_key = k
                        break

                dept_inbox_phone = settings.CHATWOOT_AREA_INBOX_PHONES.get(dept_area_key, "+553433186219")
                customer_name = payload.get('sender', {}).get('name') or "Cliente WhatsApp"
                msg_content = content

                # Tratar anexos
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

                # 1. Injetar mensagem nativa no departamento com prioridade máxima (Janela 24h ativada no milissegundo zero)
                await chatwoot_service.inject_incoming_whatsapp_message(
                    inbox_phone_number=dept_inbox_phone,
                    customer_phone=phone_number,
                    customer_name=customer_name,
                    content=msg_content or "Atendimento iniciado / Mensagem do cliente"
                )

                # 2. Em paralelo: garantir status 'open' na conversa de destino e travar o Typebot na Conta 1
                tasks = [
                    lifecycle_service.garantir_conversa_aberta(d_conv_id, account_id=dept_acc, phone_number=phone_number)
                ]
                if phone_number:
                    tasks.append(lifecycle_service.travar_bot_conta_principal(phone_number))

                await asyncio.gather(*tasks, return_exceptions=True)
                if msg_id:
                    if len(self._processed_relayed_messages) > 1000:
                        self._processed_relayed_messages.clear()
                    self._processed_relayed_messages[msg_id] = has_attachments
                return True

            except Exception as e:
                logger.error(f"[RELAY ERRO] Falha ao processar encaminhamento para Conta #{dept_acc}: {e}")

        # 3. Se não possui atendimento ativo em nenhum departamento:
        labels = conversation.get("labels") or []
        conv_status = conversation.get("status")

        if "proativo" in labels or "sistema" in labels or conv_status == "open":
            logger.info(f"[RELAY BYPASS] Conversa #{conversation_id} já possui etiquetas proativo/sistema ou status 'open'. Mantendo aberta.")
            await lifecycle_service.garantir_conversa_aberta(conversation_id, account_id=account_id)
            return True

        # Verificar histórico proativo
        is_proactive = False
        try:
            history = await chatwoot_service.get_conversation_messages(conversation_id, account_id=account_id)
            if history:
                messages_list = history if isinstance(history, list) else history.get("payload", [])
                if isinstance(messages_list, list) and messages_list:
                    sorted_msgs = sorted(messages_list, key=lambda m: m.get("id", 0))
                    for m in sorted_msgs:
                        if m.get("message_type") in (1, 3, "outgoing", "template"):
                            is_proactive = True
                            break
        except Exception as e:
            logger.error(f"[RELAY ERRO] Erro ao buscar histórico da conversa #{conversation_id}: {e}")

        is_acceptance = content_clean_test in ("ok", "ok!", "sim", "confirmado", "pode ser", "aceito", "certo", "beleza")

        if is_proactive or is_acceptance:
            logger.info(f"[RELAY BYPASS] Conversa #{conversation_id} é proativa ou recebeu aceitação ('{content}'). Abrindo conversa.")
            await lifecycle_service.garantir_conversa_aberta(conversation_id, account_id=account_id)
            return True

        logger.info(f"[RELAY TYPEBOT] Mensagem de novo atendimento recebida na Conta 1. Typebot gerencia o fluxo inicial para a conversa #{conversation_id}.")
        return False


relay_service = MessageRelayService()
