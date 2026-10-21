import logging
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone, timedelta
from fastapi import HTTPException

from app.core.config import settings
from app.core.chatwoot_service import (
    chatwoot_service,
    extract_conversations_payload,
    _phones_match,
    extract_phone_from_conversation,
    extract_phone_from_contact_info
)
from app.models.usuario import Usuario
from .lifecycle import lifecycle_service
from .helpers import (
    MAPA_NOMES_AREAS,
    _calcular_can_reply_conversa,
    _parse_timestamp,
    _is_opcao_triagem,
    _normalizar_texto_comparacao,
    format_relayed_message_content
)

logger = logging.getLogger(__name__)


def _format_timestamp_br(val) -> str:
    """Converte Unix timestamp ou ISO-8601 para data/hora no fuso de Brasília (BRT, UTC-3)."""
    ts = _parse_timestamp(val)
    if not ts:
        return ""
    try:
        dt = datetime.fromtimestamp(ts, tz=timezone(timedelta(hours=-3)))
        return dt.strftime("%d/%m/%Y às %H:%M")
    except Exception:
        return ""


class ConversationDiagnosticService:
    """
    Serviço de Diagnóstico Técnico e Recuperação Ativa de Conversas.
    Permite auditar a integridade da conversa entre a Conta Setorial e a Conta 1 (Principal),
    detectar mensagens de clientes retidas e executar sincronização corretiva imediata.
    """

    def _obter_area_e_inbox_por_account(self, account_id: int) -> tuple[str, str, str]:
        """
        Retorna (area_key, area_nome, dept_inbox_phone) a partir do account_id.
        """
        area_key = "DIRETORIA"
        for k, v in settings.CHATWOOT_AREA_ACCOUNTS.items():
            if v == account_id:
                area_key = k
                break

        area_nome = MAPA_NOMES_AREAS.get(area_key, area_key.capitalize())
        dept_inbox_phone = settings.CHATWOOT_AREA_INBOX_PHONES.get(area_key, "+553433186219")
        return area_key, area_nome, dept_inbox_phone

    async def diagnosticar_conversa(
        self,
        account_id: int,
        conversation_id: int,
        user: Optional[Usuario]
    ) -> Dict[str, Any]:
        """
        Audita em tempo real a conversa setorial e seu par correspondente na Conta 1 (Principal).
        """
        if not user or user.nivel not in ("ADMIN", "MASTER"):
            raise HTTPException(status_code=403, detail="Acesso restrito a administradores.")

        area_key, area_nome, dept_inbox_phone = self._obter_area_e_inbox_por_account(account_id)

        # 1. Obter dados da conversa no setor
        sector_conv_res = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
        if not sector_conv_res:
            raise HTTPException(status_code=404, detail=f"Conversa #{conversation_id} não encontrada na Conta #{account_id}.")

        s_dict = sector_conv_res.get("payload") if isinstance(sector_conv_res, dict) and "payload" in sector_conv_res else sector_conv_res
        if not isinstance(s_dict, dict):
            s_dict = {}

        # Identificar telefone do cliente
        phone = extract_phone_from_conversation(s_dict)
        client_name = s_dict.get("meta", {}).get("sender", {}).get("name") or "Cliente WhatsApp"

        if not phone:
            sender_id = (
                s_dict.get("meta", {}).get("sender", {}).get("id") or
                s_dict.get("contact_inbox", {}).get("contact_id") or
                s_dict.get("contact", {}).get("id")
            )
            if sender_id:
                c_info = await chatwoot_service._request("GET", f"contacts/{sender_id}", account_id=account_id)
                if c_info:
                    phone = extract_phone_from_contact_info(c_info)
                    if isinstance(c_info, dict) and c_info.get("name"):
                        client_name = c_info.get("name")

        # 2. Obter mensagens da conversa do setor
        sector_msgs_res = await chatwoot_service.get_conversation_messages(conversation_id, account_id=account_id)
        sector_msgs: List[dict] = sector_msgs_res if isinstance(sector_msgs_res, list) else (sector_msgs_res.get("payload", []) if isinstance(sector_msgs_res, dict) else [])
        sector_can_reply = _calcular_can_reply_conversa(s_dict, sector_msgs)

        def _format_msg(m: dict) -> dict:
            sender_obj = m.get("sender") or {}
            sender_name = sender_obj.get("name") if isinstance(sender_obj, dict) else "Atendente"
            msg_type = m.get("message_type")
            is_client = (msg_type in (0, "incoming"))
            ts_fmt = _format_timestamp_br(m.get("created_at"))
            return {
                "id": m.get("id"),
                "message_type": msg_type,
                "is_client": is_client,
                "is_private": bool(m.get("private")),
                "sender": "Cliente" if is_client else sender_name,
                "content": m.get("content") or "",
                "created_at": m.get("created_at"),
                "created_at_fmt": ts_fmt
            }

        sector_recent = [_format_msg(m) for m in sorted(sector_msgs, key=lambda x: x.get("id", 0), reverse=True)[:5]]

        # 3. Investigar conversa vinculada na Conta 1 (Principal)
        main_acc = settings.CHATWOOT_ACCOUNT_ID
        main_conv_id = None
        main_conv_dict = {}
        main_msgs: List[dict] = []

        if phone:
            main_conv_id = await chatwoot_service.find_conversation_by_phone(phone, main_acc, only_open=False)
            if main_conv_id:
                main_conv_res = await chatwoot_service._request("GET", f"conversations/{main_conv_id}", account_id=main_acc)
                if main_conv_res:
                    main_conv_dict = main_conv_res.get("payload") if isinstance(main_conv_res, dict) and "payload" in main_conv_res else main_conv_res
                    if not isinstance(main_conv_dict, dict):
                        main_conv_dict = {}

                main_msgs_res = await chatwoot_service.get_conversation_messages(main_conv_id, account_id=main_acc)
                main_msgs = main_msgs_res if isinstance(main_msgs_res, list) else (main_msgs_res.get("payload", []) if isinstance(main_msgs_res, dict) else [])

        main_can_reply = _calcular_can_reply_conversa(main_conv_dict, main_msgs) if main_conv_dict else False
        main_recent = [_format_msg(m) for m in sorted(main_msgs, key=lambda x: x.get("id", 0), reverse=True)[:5]]

        # 4. Detectar mensagens pendentes (recebidas na Conta 1 mas ausentes na conta setorial)
        sector_incoming_texts = {
            _normalizar_texto_comparacao(m.get("content"))
            for m in sector_msgs
            if m.get("message_type") in (0, "incoming") and not m.get("private")
        }

        sector_created_ts = _parse_timestamp(s_dict.get("created_at") or s_dict.get("timestamp"))
        if sector_created_ts == 0 and sector_msgs:
            valid_ts = [_parse_timestamp(m.get("created_at")) for m in sector_msgs if _parse_timestamp(m.get("created_at")) > 0]
            if valid_ts:
                sector_created_ts = min(valid_ts)

        missing_messages = []
        if main_msgs:
            # Mensagens incoming do cliente na Conta 1
            main_incoming = [
                m for m in main_msgs
                if m.get("message_type") in (0, "incoming") and not m.get("private")
            ]
            for m in main_incoming:
                raw_content = m.get("content") or ""
                # Ignorar ecos de botões de menu e opções de triagem
                if _is_opcao_triagem(raw_content):
                    continue

                # Corte temporal: mensagens anteriores à criação da conversa setorial
                # pertencem à triagem e já constam no histórico da transferência
                m_ts = _parse_timestamp(m.get("created_at"))
                if sector_created_ts > 0 and m_ts > 0 and m_ts < (sector_created_ts - 5):
                    continue

                c_text = _normalizar_texto_comparacao(raw_content)
                if c_text and c_text not in sector_incoming_texts:
                    missing_messages.append(_format_msg(m))

        # 5. Consultar cache em memória
        cached_dept = chatwoot_service.obter_ativo_departamento(phone) if phone else None

        # 6. Avaliação diagnóstica consolidada
        if missing_messages:
            diag_state = "desincronizado"
            diag_badge = "rose"
            diag_title = "Mensagem do Cliente Retida na Conta 1"
            diag_summary = f"{len(missing_messages)} mensagem(ns) do cliente recebida(s) na Linha Oficial (Conta 1) que ainda não foram repassadas para este setor."
            can_recover = True
        elif not sector_can_reply:
            diag_state = "janela_fechada"
            diag_badge = "amber"
            diag_title = "Janela Meta de 24h Fechada"
            diag_summary = "A janela de 24 horas está fechada no Chatwoot. Dispare um Template Meta ou use a Ação Corretiva para forçar o re-engajamento."
            can_recover = True
        else:
            diag_state = "ok"
            diag_badge = "emerald"
            diag_title = "Atendimento 100% Sincronizado"
            diag_summary = "A janela de 24 horas está aberta e todas as mensagens do cliente estão sincronizadas no setor."
            can_recover = False

        return {
            "status": "success",
            "conversation_id": conversation_id,
            "account_id": account_id,
            "area_key": area_key,
            "area_nome": area_nome,
            "inbox_phone": dept_inbox_phone,
            "client_name": client_name,
            "client_phone": phone or "--",
            "sector_conversation": {
                "id": conversation_id,
                "account_id": account_id,
                "status": s_dict.get("status") or "open",
                "can_reply": sector_can_reply,
                "labels": s_dict.get("labels") or [],
                "assignee": s_dict.get("meta", {}).get("assignee", {}).get("name") if isinstance(s_dict.get("meta"), dict) else None,
                "last_activity_at": s_dict.get("last_activity_at") or s_dict.get("timestamp"),
                "messages_count": len(sector_msgs),
                "recent_messages": sector_recent
            },
            "main_conversation": {
                "id": main_conv_id,
                "account_id": main_acc,
                "status": main_conv_dict.get("status") if main_conv_dict else "inexistente",
                "can_reply": main_can_reply,
                "labels": main_conv_dict.get("labels") or [],
                "messages_count": len(main_msgs),
                "recent_messages": main_recent
            },
            "cache_active": cached_dept,
            "diagnostico": {
                "state": diag_state,
                "badge_color": diag_badge,
                "title": diag_title,
                "summary": diag_summary,
                "missing_messages_count": len(missing_messages),
                "missing_messages": missing_messages,
                "can_recover": can_recover
            }
        }

    async def recuperar_conversa(
        self,
        account_id: int,
        conversation_id: int,
        user: Optional[Usuario]
    ) -> Dict[str, Any]:
        """
        Executa a Ação Corretiva:
        1. Injeta mensagens pendentes retidas na Conta 1 via Meta Webhook nativo.
        2. Garante status 'open' e atribuição correta no setor.
        3. Trava o Typebot na Conta 1 e atualiza o cache em memória.
        4. Registra Nota Privada de auditoria no histórico do chat.
        """
        if not user or user.nivel not in ("ADMIN", "MASTER"):
            raise HTTPException(status_code=403, detail="Acesso restrito a administradores.")

        diag = await self.diagnosticar_conversa(account_id, conversation_id, user)
        phone = diag.get("client_phone")
        client_name = diag.get("client_name") or "Cliente WhatsApp"
        inbox_phone = diag.get("inbox_phone") or "+553433186219"
        missing_messages = diag.get("diagnostico", {}).get("missing_messages", [])

        injected_count = 0

        # 1. Injetar mensagens pendentes da Conta 1
        if missing_messages:
            for m in reversed(missing_messages):
                raw_content = m.get("content") or ""
                m_atts = m.get("attachments") or []
                content = format_relayed_message_content(raw_content, m_atts).strip()
                if content and not _is_opcao_triagem(content):
                    ts_fmt = m.get("created_at_fmt") or _format_timestamp_br(m.get("created_at"))
                    if ts_fmt and not content.startswith("🕒") and not content.startswith("👤"):
                        msg_to_inject = f"🕒 [Enviada pelo cliente em {ts_fmt}]:\n{content}"
                    else:
                        msg_to_inject = content
                    await chatwoot_service.inject_incoming_whatsapp_message(
                        inbox_phone_number=inbox_phone,
                        customer_phone=phone,
                        customer_name=client_name,
                        content=msg_to_inject
                    )
                    injected_count += 1
        else:
            # Re-engajamento forçado para recalcular janela de 24h
            await chatwoot_service.inject_incoming_whatsapp_message(
                inbox_phone_number=inbox_phone,
                customer_phone=phone,
                customer_name=client_name,
                content="Atendimento sincronizado pelo suporte"
            )
            injected_count = 1

        # 2. Garantir conversa aberta no setor
        user_email = user.email if user else None
        agent_id_destino = await chatwoot_service.get_agent_by_email(
            email=user_email,
            user_name=user.nome if user else "Atendente",
            account_id=account_id
        )

        await lifecycle_service.garantir_conversa_aberta(
            conversation_id=conversation_id,
            account_id=account_id,
            agent_id=agent_id_destino,
            agent_email=user_email,
            phone_number=phone
        )

        # 3. Travar Typebot na Conta 1 e atualizar cache
        if phone:
            await lifecycle_service.travar_bot_conta_principal(phone)
            chatwoot_service.registrar_ativo_departamento(phone, account_id, conversation_id)

        # 4. Inserir Nota Privada para histórico de auditoria
        user_nome = user.nome if user else "Administrador"
        note_text = (
            f"⚡ [Diagnóstico SaaS] Sincronização forçada executada por {user_nome}. "
            f"Janela 24h reativada e {injected_count} mensagem(ns) repassada(s) para este setor."
        )
        try:
            await chatwoot_service.send_message_with_attachments(
                conversation_id=conversation_id,
                content=note_text,
                is_private=True,
                account_id=account_id,
                sender_name=user_nome
            )
        except Exception as e:
            logger.warning(f"[DIAGNOSTICO] Falha ao registrar nota privada de auditoria: {e}")

        logger.info(f"[DIAGNOSTICO SUCESSO] Conversa #{conversation_id} (Conta {account_id}) sincronizada por {user_nome}. Injeções={injected_count}")

        return {
            "status": "success",
            "message": f"Sincronização concluída com sucesso! {injected_count} mensagem(ns) repassada(s) e Janela 24h reativada.",
            "injected_count": injected_count,
            "conversation_id": conversation_id,
            "account_id": account_id
        }

    async def verificar_status_sincronizacao(
        self,
        account_id: int,
        conversation_id: int
    ) -> Dict[str, Any]:
        """
        Verificação rápida de integridade: detecta se existem mensagens da linha principal (Conta 1)
        que ainda não foram entregues nesta conversa de departamento.
        Não exige privilégios de ADMIN para permitir aviso ao vivo ao atendente.
        """
        try:
            sector_conv_res = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
            if not sector_conv_res:
                return {"desincronizado": False, "missing_count": 0, "missing_messages": []}

            s_dict = sector_conv_res.get("payload") if isinstance(sector_conv_res, dict) and "payload" in sector_conv_res else sector_conv_res
            if not isinstance(s_dict, dict):
                s_dict = {}

            phone = extract_phone_from_conversation(s_dict)
            if not phone:
                sender_id = (
                    s_dict.get("meta", {}).get("sender", {}).get("id") or
                    s_dict.get("contact_inbox", {}).get("contact_id") or
                    s_dict.get("contact", {}).get("id")
                )
                if sender_id:
                    c_info = await chatwoot_service._request("GET", f"contacts/{sender_id}", account_id=account_id)
                    if c_info:
                        phone = extract_phone_from_contact_info(c_info)

            if not phone:
                return {"desincronizado": False, "missing_count": 0, "missing_messages": []}

            # Mensagens do setor
            sector_msgs_res = await chatwoot_service.get_conversation_messages(conversation_id, account_id=account_id)
            sector_msgs: List[dict] = sector_msgs_res if isinstance(sector_msgs_res, list) else (sector_msgs_res.get("payload", []) if isinstance(sector_msgs_res, dict) else [])
            
            sector_incoming_texts = set()
            for m in sector_msgs:
                if m.get("message_type") in (0, "incoming") and not m.get("private"):
                    raw = (m.get("content") or "").strip().lower()
                    if raw:
                        sector_incoming_texts.add(raw)
                        clean = _normalizar_texto_comparacao(raw)
                        if clean:
                            sector_incoming_texts.add(clean)

            # Obter timestamp de criação da conversa setorial para corte temporal
            sector_created_ts = _parse_timestamp(s_dict.get("created_at") or s_dict.get("timestamp"))
            if sector_created_ts == 0 and sector_msgs:
                valid_ts = [_parse_timestamp(m.get("created_at")) for m in sector_msgs if _parse_timestamp(m.get("created_at")) > 0]
                if valid_ts:
                    sector_created_ts = min(valid_ts)

            # Mensagens da Conta 1
            main_acc = settings.CHATWOOT_ACCOUNT_ID
            main_conv_id = await chatwoot_service.find_conversation_by_phone(phone, main_acc, only_open=False)
            if not main_conv_id:
                return {"desincronizado": False, "missing_count": 0, "missing_messages": []}

            main_msgs_res = await chatwoot_service.get_conversation_messages(main_conv_id, account_id=main_acc)
            main_msgs = main_msgs_res if isinstance(main_msgs_res, list) else (main_msgs_res.get("payload", []) if isinstance(main_msgs_res, dict) else [])

            missing_messages = []
            for m in main_msgs:
                if m.get("message_type") in (0, "incoming") and not m.get("private"):
                    raw_content = m.get("content") or ""
                    # 1. Ignorar escolhas de menu de triagem e botões
                    if _is_opcao_triagem(raw_content):
                        continue

                    # 2. Corte temporal: mensagens enviadas antes da abertura da conversa no setor
                    # pertencem à triagem e já constam na nota de transferência
                    m_ts = _parse_timestamp(m.get("created_at"))
                    if sector_created_ts > 0 and m_ts > 0 and m_ts < (sector_created_ts - 5):
                        continue

                    raw = raw_content.strip().lower()
                    clean = _normalizar_texto_comparacao(raw)
                    ja_existe = (
                        clean in sector_incoming_texts or
                        raw in sector_incoming_texts or
                        any(clean in s for s in sector_incoming_texts if clean and len(clean) >= 4)
                    )
                    if not ja_existe:
                        missing_messages.append({
                            "id": m.get("id"),
                            "content": m.get("content") or "",
                            "created_at": m.get("created_at"),
                            "created_at_fmt": _format_timestamp_br(m.get("created_at"))
                        })

            return {
                "desincronizado": len(missing_messages) > 0,
                "missing_count": len(missing_messages),
                "missing_messages": missing_messages,
                "conversation_id": conversation_id,
                "account_id": account_id
            }
        except Exception as e:
            logger.error(f"[SYNC STATUS ERRO] Falha ao verificar sincronização da conversa #{conversation_id} (Conta {account_id}): {e}")
            return {"desincronizado": False, "missing_count": 0, "missing_messages": []}

    async def sincronizar_mensagens_retidas(
        self,
        account_id: int,
        conversation_id: int,
        user: Optional[Usuario]
    ) -> Dict[str, Any]:
        """
        Sincroniza mensagens retidas na Conta 1 para o setor preservando horário real de envio.
        Pode ser acionado diretamente pelo operador na conversa da Central de Atendimento.
        """
        area_key, area_nome, dept_inbox_phone = self._obter_area_e_inbox_por_account(account_id)

        # 1. Obter conversa do setor
        sector_conv_res = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
        if not sector_conv_res:
            raise HTTPException(status_code=404, detail=f"Conversa #{conversation_id} não encontrada na Conta #{account_id}.")

        s_dict = sector_conv_res.get("payload") if isinstance(sector_conv_res, dict) and "payload" in sector_conv_res else sector_conv_res
        if not isinstance(s_dict, dict):
            s_dict = {}

        phone = extract_phone_from_conversation(s_dict)
        client_name = s_dict.get("meta", {}).get("sender", {}).get("name") or "Cliente WhatsApp"
        if not phone:
            sender_id = (
                s_dict.get("meta", {}).get("sender", {}).get("id") or
                s_dict.get("contact_inbox", {}).get("contact_id") or
                s_dict.get("contact", {}).get("id")
            )
            if sender_id:
                c_info = await chatwoot_service._request("GET", f"contacts/{sender_id}", account_id=account_id)
                if c_info:
                    phone = extract_phone_from_contact_info(c_info)
                    if isinstance(c_info, dict) and c_info.get("name"):
                        client_name = c_info.get("name")

        if not phone:
            raise HTTPException(status_code=400, detail="Telefone do cliente não identificado.")

        # 2. Obter mensagens faltantes
        status_info = await self.verificar_status_sincronizacao(account_id, conversation_id)
        missing_messages = status_info.get("missing_messages", [])

        injected_count = 0
        if missing_messages:
            for m in reversed(missing_messages):
                raw_content = m.get("content") or ""
                m_atts = m.get("attachments") or []
                content = format_relayed_message_content(raw_content, m_atts).strip()
                if content and not _is_opcao_triagem(content):
                    ts_fmt = m.get("created_at_fmt") or _format_timestamp_br(m.get("created_at"))
                    if ts_fmt and not content.startswith("🕒") and not content.startswith("👤"):
                        msg_to_inject = f"🕒 [Enviada pelo cliente em {ts_fmt}]:\n{content}"
                    else:
                        msg_to_inject = content
                    await chatwoot_service.inject_incoming_whatsapp_message(
                        inbox_phone_number=dept_inbox_phone,
                        customer_phone=phone,
                        customer_name=client_name,
                        content=msg_to_inject
                    )
                    injected_count += 1
        else:
            logger.info(f"[SINCRONIZACAO DIRETA] Nenhuma mensagem pendente para injetar na Conversa #{conversation_id} (Conta {account_id}).")

        # 3. Garantir conversa aberta e atribuída
        user_email = user.email if user else None
        agent_id_destino = await chatwoot_service.get_agent_by_email(
            email=user_email,
            user_name=user.nome if user else "Atendente",
            account_id=account_id
        )

        await lifecycle_service.garantir_conversa_aberta(
            conversation_id=conversation_id,
            account_id=account_id,
            agent_id=agent_id_destino,
            agent_email=user_email,
            phone_number=phone
        )

        # 4. Travar Typebot na Conta 1 e registrar no cache
        await lifecycle_service.travar_bot_conta_principal(phone)
        chatwoot_service.registrar_ativo_departamento(phone, account_id, conversation_id)

        user_nome = user.nome if user else "Atendente"
        logger.info(f"[SINCRONIZACAO DIRETA SUCESSO] Conversa #{conversation_id} (Conta {account_id}) sincronizada por {user_nome}. Injeções={injected_count}")

        return {
            "status": "success",
            "message": f"{injected_count} mensagem(ns) sincronizada(s) com sucesso!",
            "injected_count": injected_count,
            "conversation_id": conversation_id,
            "account_id": account_id
        }


diagnostic_service = ConversationDiagnosticService()
