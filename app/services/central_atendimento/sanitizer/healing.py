"""
Módulo de Auto-Cura de Janela 24h e Sincronização Ativa de Mensagens Retidas
Central de Atendimento - Janio Pontes Contabilidade
"""
import logging
from typing import Optional, Dict, Any, List

from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service
from app.services.central_atendimento.helpers import (
    _parse_timestamp,
    _is_opcao_triagem,
    _normalizar_texto_comparacao,
    _calcular_can_reply_conversa,
    format_relayed_message_content
)
from app.services.central_atendimento.diagnostic._common import (
    _format_timestamp_br,
    _obter_area_e_inbox_por_account
)

logger = logging.getLogger(__name__)


async def curar_e_sincronizar_janela(
    account_id: int,
    conversation_id: int,
    phone_number: Optional[str],
    client_name: Optional[str] = None
) -> Dict[str, Any]:
    """
    Executa a auto-cura de sincronização e reativação da janela de 24h no setor:
    1. Localiza a conversa correspondente na Linha Oficial (Conta 1).
    2. Identifica mensagens do cliente retidas na Conta 1 e as injeta no setor via Meta Webhook nativo.
    3. Se a janela de 24h estiver fechada no setor e nenhuma mensagem foi injetada, força o re-engajamento via Meta Webhook.
    4. Re-registra ativamente o roteamento departamental em memória para não perder novas respostas.
    5. Invalida o cache em memória da Central de Atendimento para atualização imediata da tela.
    """
    # 1. Invalidar cache da conversa no FastAPI
    try:
        from app.routers.central_atendimento.messages import invalidar_cache_mensagens
        invalidar_cache_mensagens(account_id, conversation_id)
    except Exception as exc:
        logger.debug(f"[HEALING] Não foi possível invalidar cache de mensagens: {exc}")

    # Sanitização na Conta 1 (Principal) não requer injeção cruzada
    if account_id == settings.CHATWOOT_ACCOUNT_ID or not phone_number:
        return {
            "sincronizadas": 0,
            "janela_reativada": False
        }

    area_key, area_nome, dept_inbox_phone = _obter_area_e_inbox_por_account(account_id)
    safe_name = client_name or "Cliente WhatsApp"
    injected_count = 0
    janela_reativada = False

    try:
        # 2. Obter histórico de mensagens do setor
        sector_msgs_res = await chatwoot_service.get_conversation_messages(conversation_id, account_id=account_id)
        sector_msgs: List[dict] = sector_msgs_res if isinstance(sector_msgs_res, list) else (
            sector_msgs_res.get("payload", []) if isinstance(sector_msgs_res, dict) else []
        )

        sector_incoming_texts = {
            _normalizar_texto_comparacao(m.get("content"))
            for m in sector_msgs
            if m.get("message_type") in (0, "incoming") and not m.get("private")
        }

        # Obter timestamp da conversa setorial
        sector_created_ts = 0
        if sector_msgs:
            valid_ts = [_parse_timestamp(m.get("created_at")) for m in sector_msgs if _parse_timestamp(m.get("created_at")) > 0]
            if valid_ts:
                sector_created_ts = min(valid_ts)

        # 3. Investigar mensagens na Linha Oficial (Conta 1)
        main_acc = settings.CHATWOOT_ACCOUNT_ID
        main_conv_id = await chatwoot_service.find_conversation_by_phone(phone_number, main_acc, only_open=False)
        missing_messages = []

        if main_conv_id:
            main_msgs_res = await chatwoot_service.get_conversation_messages(main_conv_id, account_id=main_acc)
            main_msgs = main_msgs_res if isinstance(main_msgs_res, list) else (
                main_msgs_res.get("payload", []) if isinstance(main_msgs_res, dict) else []
            )

            main_incoming = [
                m for m in main_msgs
                if m.get("message_type") in (0, "incoming") and not m.get("private")
            ]

            for m in main_incoming:
                raw_content = m.get("content") or ""
                if _is_opcao_triagem(raw_content):
                    continue

                m_ts = _parse_timestamp(m.get("created_at"))
                if sector_created_ts > 0 and m_ts > 0 and m_ts < (sector_created_ts - 5):
                    continue

                c_text = _normalizar_texto_comparacao(raw_content)
                if c_text and c_text not in sector_incoming_texts:
                    missing_messages.append(m)

        # 4. Injetar mensagens pendentes via Meta Webhook
        if missing_messages:
            for m in reversed(missing_messages):
                raw_content = m.get("content") or ""
                m_atts = m.get("attachments") or []
                content = format_relayed_message_content(raw_content, m_atts).strip()
                if content and not _is_opcao_triagem(content):
                    ts_fmt = _format_timestamp_br(m.get("created_at"))
                    if ts_fmt and not content.startswith("🕒") and not content.startswith("👤"):
                        msg_to_inject = f"🕒 [Enviada pelo cliente em {ts_fmt}]:\n{content}"
                    else:
                        msg_to_inject = content
                    sucesso = await chatwoot_service.inject_incoming_whatsapp_message(
                        inbox_phone_number=dept_inbox_phone,
                        customer_phone=phone_number,
                        customer_name=safe_name,
                        content=msg_to_inject
                    )
                    if sucesso:
                        injected_count += 1
            if injected_count > 0:
                janela_reativada = True
                logger.info(f"[HEALING] {injected_count} mensagem(ns) retida(s) sincronizada(s) no setor {area_nome}.")

        # 5. Se não havia mensagens retidas, verificar se a janela setorial está fechada
        if injected_count == 0:
            can_reply_atual = _calcular_can_reply_conversa(messages=sector_msgs)
            if not can_reply_atual:
                # Reativação sintética via Meta Webhook nativo
                sucesso = await chatwoot_service.inject_incoming_whatsapp_message(
                    inbox_phone_number=dept_inbox_phone,
                    customer_phone=phone_number,
                    customer_name=safe_name,
                    content="Atendimento sincronizado pelo suporte"
                )
                if sucesso:
                    janela_reativada = True
                    logger.info(f"[HEALING] Janela 24h Meta reativada sinteticamente no setor {area_nome} via Webhook.")

        # 6. Re-registrar no cache departamental em memória
        chatwoot_service.registrar_ativo_departamento(phone_number, account_id, conversation_id)
        digits = "".join(filter(str.isdigit, phone_number))
        if digits:
            chatwoot_service.registrar_ativo_departamento(digits, account_id, conversation_id)

    except Exception as e:
        logger.error(f"[HEALING ERRO] Falha durante auto-cura da conversa #{conversation_id} (Conta {account_id}): {e}")

    return {
        "sincronizadas": injected_count,
        "janela_reativada": janela_reativada
    }
