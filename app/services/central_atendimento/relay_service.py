import re
import asyncio
import logging
from typing import Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.chatwoot_service import (
    chatwoot_service,
    _phones_match,
    extract_conversations_payload,
    extract_phone_from_contact_info,
    extract_phone_from_conversation
)
from .lifecycle import lifecycle_service
from .helpers import _is_opcao_triagem, format_relayed_message_content
from .triage import (
    eh_mensagem_agradecimento_ou_despedida,
    obter_resposta_despedida_cordial
)

logger = logging.getLogger(__name__)


class MessageRelayService:
    """
    Serviço central de roteamento inteligente e relay de mensagens entre a Conta 1 (Principal)
    e as Contas Setoriais (Contas 2 a 6) do Chatwoot.
    """

    _processed_relayed_messages: dict = {}
    _last_despedida_sent: dict = {}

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

    async def processar_mensagem_incoming(self, payload: dict, db: Optional[Session] = None) -> bool:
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

        content_clean = (content or "").strip().lower()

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
        # Ignorar opções do menu legado do Typebot SOMENTE se a IA Nativa NÃO estiver aguardando escolha numérica de desambiguação de empresa
        digits = re.sub(r'[^0-9]', '', str(phone_number))
        is_awaiting_company = False
        if settings.AI_TRIAGE_ENABLED:
            from .ai_triage_service import ai_triage_service
            sessao = ai_triage_service._session_states.get(digits)
            if sessao and sessao.get("stage") == "awaiting_company" and content and content.strip().isdigit():
                is_awaiting_company = True

        if not is_awaiting_company and _is_opcao_triagem(content):
            logger.info(f"[RELAY TYPEBOT] Ignorando escolha de menu de triagem legado do Typebot: '{content}'")
            return True


        # 2. Se a mensagem chegou na Conta 1 (Principal):
        is_admin = False
        if settings.AI_TRIAGE_ENABLED:
            from .ai_triage_service import is_admin_phone, ai_triage_service
            is_admin = is_admin_phone(phone_number)

        # 2.1 Comando de reset de ambiente para Administradores
        if is_admin and content_clean in ("#reset", "#reiniciar", "#limpar"):
            logger.info(f"[RELAY RESET] Comando de reset recebido do Administrador {phone_number}. Limpando histórico e cache.")
            chatwoot_service.limpar_ativo_departamento(phone_number)
            digits = re.sub(r'[^0-9]', '', str(phone_number))
            import time
            agora_ts = time.time()
            ai_triage_service._session_states[digits] = {
                "conversation_id": conversation_id,
                "ja_saudou": False,
                "reset_at": agora_ts,
                "updated_at": agora_ts
            }
            
            # Encerra conversas nos departamentos setoriais em paralelo
            close_tasks = []
            for d_acc in settings.CHATWOOT_AREA_ACCOUNTS.values():
                close_tasks.append(chatwoot_service.resolve_other_conversations_for_phone(phone_number, account_id=d_acc))
            await asyncio.gather(*close_tasks, return_exceptions=True)

            # Na Conta 1: Mantém a conversa ABERTA, atribuída ao agente do sistema (12) e com trava anti-bot.
            # Se for marcada como 'resolved' na Conta 1, o Chatwoot abre uma conversa 'pending' na próxima mensagem e dispara o Typebot!
            await lifecycle_service.travar_bot_conta_principal(phone_number)

            msg_reset = (
                "🔄 *Ambiente de Testes Resetado com Sucesso!*\n\n"
                "• Cache de atendimento: Limpo\n"
                "• Atendimentos setoriais: Resolvidos\n"
                "• Trava do bot: Ativa\n\n"
                "Você já pode enviar uma nova mensagem para iniciar o teste da triagem com IA!"
            )
            if conversation_id:
                await chatwoot_service.send_message_with_attachments(
                    conversation_id=conversation_id,
                    content=msg_reset,
                    is_private=False,
                    account_id=settings.CHATWOOT_ACCOUNT_ID
                )
            if msg_id:
                self._processed_relayed_messages[msg_id] = has_attachments
            return True

        department_accounts = [acc for acc in settings.CHATWOOT_AREA_ACCOUNTS.values() if acc != settings.CHATWOOT_ACCOUNT_ID]

        active_target_acc = None
        active_target_conv_id = None
        active_target_is_open = True
        active_target_assignee = None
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
                        active_target_is_open = True
                        active_target_assignee = c_dict.get("meta", {}).get("assignee") or c_dict.get("assignee")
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
                            "activity_time": activity_time,
                            "assignee": c_dict.get("meta", {}).get("assignee") or c_dict.get("assignee")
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
                active_target_is_open = True
                active_target_assignee = open_candidates[0].get("assignee")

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

        # Prioridade 1.5: Atendimentos Recentes (< 24h)
        # - Se houver atendimento recente ABERTO ou PENDENTE, reabre e encaminha ao departamento.
        # - Se o atendimento anterior já foi ENCERRADO (resolved):
        #   * Se a IA Nativa estiver habilitada: NÃO reabre direto no departamento. Identifica a área recente e delega o acolhimento à IA da Conta 1.
        #   * Se a IA Nativa estiver desabilitada (legado) e não for admin: mantém a reabertura automática legada.
        recent_closed_dept = None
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
                target_status = target.get("status")
                is_open_candidate = (target_status in ("open", "pending", "bot"))

                if is_open_candidate:
                    active_target_acc = target["account_id"]
                    active_target_conv_id = target["conversation_id"]
                    active_target_is_open = True
                    logger.info(
                        f"[RELAY AUTO-REOPEN] Cliente {phone_number} possui atendimento aberto/pendente recente (#{active_target_conv_id}) "
                        f"no depto #{active_target_acc} (status: {target_status}). Encaminhando via Meta Webhook."
                    )
                    chatwoot_service.registrar_ativo_departamento(phone_number, active_target_acc, active_target_conv_id)
                else:
                    for k, v in settings.CHATWOOT_AREA_ACCOUNTS.items():
                        if v == target["account_id"]:
                            recent_closed_dept = k
                            break

                    if not settings.AI_TRIAGE_ENABLED and not is_admin:
                        active_target_acc = target["account_id"]
                        active_target_conv_id = target["conversation_id"]
                        active_target_is_open = False
                        logger.info(
                            f"[RELAY AUTO-REOPEN LEGADO] Cliente {phone_number} reabrindo atendimento encerrado (#{active_target_conv_id}) "
                            f"no depto #{active_target_acc} (<24h)."
                        )
                        chatwoot_service.registrar_ativo_departamento(phone_number, active_target_acc, active_target_conv_id)
                    else:
                        logger.info(
                            f"[RELAY IA-CONTEXT] Cliente {phone_number} possui atendimento recente encerrado (#{target['conversation_id']}) "
                            f"no depto {recent_closed_dept} (Conta #{target['account_id']}). Delegando acolhimento contextualizado para IA na Conta 1."
                        )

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

                # Tratar anexos e contatos compartilhados de forma estruturada
                attachments_list = payload.get("attachments") or conversation.get("attachments") or []
                msg_content = format_relayed_message_content(content, attachments_list)

                # 1. Injetar mensagem nativa no departamento com prioridade máxima (Janela 24h ativada no milissegundo zero)
                await chatwoot_service.inject_incoming_whatsapp_message(
                    inbox_phone_number=dept_inbox_phone,
                    customer_phone=phone_number,
                    customer_name=customer_name,
                    content=msg_content or "Atendimento iniciado / Mensagem do cliente"
                )

                # 2. Em paralelo: garantir status 'open' apenas se a conversa já estava aberta e travar o Typebot na Conta 1
                tasks = []
                if active_target_is_open:
                    tasks.append(lifecycle_service.garantir_conversa_aberta(d_conv_id, account_id=dept_acc, phone_number=phone_number))
                if phone_number:
                    tasks.append(lifecycle_service.travar_bot_conta_principal(phone_number))

                # 3. Fechamento Cordial Automático (Zero Vácuo pós-triagem / fora de expediente)
                # Proteção: NUNCA interrompe se houver atendente humano atribuído na conversa do departamento
                is_human_assigned = False
                if active_target_assignee:
                    if isinstance(active_target_assignee, dict):
                        a_email = str(active_target_assignee.get("email") or "").lower()
                        is_human_assigned = bool(active_target_assignee.get("id")) and "bot" not in a_email and "sistema" not in a_email
                    elif isinstance(active_target_assignee, int):
                        is_human_assigned = True

                if settings.AI_TRIAGE_ENABLED and not is_human_assigned and eh_mensagem_agradecimento_ou_despedida(content):
                    digits = re.sub(r'[^0-9]', '', str(phone_number))
                    import time
                    agora_ts = time.time()
                    if agora_ts - self._last_despedida_sent.get(digits, 0) > 14400:  # 4 horas de cooldown
                        self._last_despedida_sent[digits] = agora_ts
                        resposta_despedida = obter_resposta_despedida_cordial(nome_contato=customer_name)
                        logger.info(f"[RELAY DESPEDIDA] Enviando encerramento cordial para {phone_number} na Conta 1: '{resposta_despedida}'")
                        if conversation_id:
                            tasks.append(chatwoot_service.send_message_with_attachments(
                                conversation_id=conversation_id,
                                content=resposta_despedida,
                                is_private=False,
                                account_id=settings.CHATWOOT_ACCOUNT_ID
                            ))
                        tasks.append(chatwoot_service._request(
                            method="POST",
                            endpoint=f"conversations/{d_conv_id}/messages",
                            data={
                                "content": f"🤖 Resposta cordial enviada automaticamente ao cliente: \"{resposta_despedida}\"",
                                "message_type": "outgoing",
                                "private": True
                            },
                            account_id=dept_acc
                        ))

                if tasks:
                    await asyncio.gather(*tasks, return_exceptions=True)
                if msg_id:
                    if len(self._processed_relayed_messages) > 1000:
                        self._processed_relayed_messages.clear()
                    self._processed_relayed_messages[msg_id] = has_attachments
                return True

            except Exception as e:
                logger.error(f"[RELAY ERRO] Falha ao processar encaminhamento para Conta #{dept_acc}: {e}")

        # 3. Triagem por Inteligência Artificial Nativa no SaaS (se habilitada e número elegível)
        if settings.AI_TRIAGE_ENABLED:
            from .ai_triage_service import ai_triage_service
            # Não intercepta aceitação de mensagens proativas ("OK", "Sim", etc.)
            is_acceptance = content_clean in ("ok", "ok!", "sim", "confirmado", "pode ser", "aceito", "certo", "beleza")
            if not is_acceptance:
                payload["_depto_recente"] = recent_closed_dept
                if db is not None:
                    interceptou = await ai_triage_service.interceptar_e_processar(payload, db=db, depto_recente=recent_closed_dept)
                    if interceptou:
                        return True
                else:
                    from app.database import SessionLocal
                    with SessionLocal() as session:
                        interceptou = await ai_triage_service.interceptar_e_processar(payload, db=session, depto_recente=recent_closed_dept)
                        if interceptou:
                            return True

        # 4. Se não interceptado pela IA (clientes fora da whitelist ou IA desabilitada):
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

        is_acceptance = content_clean in ("ok", "ok!", "sim", "confirmado", "pode ser", "aceito", "certo", "beleza")

        if is_proactive or is_acceptance:
            logger.info(f"[RELAY BYPASS] Conversa #{conversation_id} é proativa ou recebeu aceitação ('{content}'). Abrindo conversa.")
            await lifecycle_service.garantir_conversa_aberta(conversation_id, account_id=account_id)
            return True

        logger.info(f"[RELAY TYPEBOT] Mensagem de novo atendimento recebida na Conta 1. Typebot gerencia o fluxo inicial para a conversa #{conversation_id}.")
        return False


relay_service = MessageRelayService()
