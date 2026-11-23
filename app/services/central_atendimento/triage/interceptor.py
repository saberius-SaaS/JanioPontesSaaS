"""
Interceptador de Webhook Chatwoot e Gestão de Sessões da Triagem IA
Central de Atendimento - Janio Pontes Contabilidade
"""
import re
import time
import asyncio
import logging
from typing import Optional, Any
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service
from app.services.central_atendimento.lifecycle import lifecycle_service
from app.services.central_atendimento.ai_triage_crm_service import buscar_contexto_crm
from .rules import (
    eh_mensagem_abertura,
    verificar_se_ja_saudou_pelo_historico,
    is_admin_phone
)

logger = logging.getLogger(__name__)


async def interceptar_e_processar_core(
    payload: dict,
    db: Session,
    triage_service: Any,
    depto_recente: Optional[str] = None
) -> bool:
    """
    Intercepta mensagens recebidas na Conta 1 (WhatsApp Oficial) para atendimento com IA Nativa.
    Retorna True se a mensagem foi tratada pela IA (impedindo fallback para o Typebot).
    """
    if not settings.AI_TRIAGE_ENABLED:
        return False

    event = payload.get("event")
    message_type = payload.get("message_type")
    if event != "message_created" or message_type != "incoming":
        return False

    conversation = payload.get("conversation") or {}
    conversation_id = conversation.get("id") or payload.get("conversation_id")
    account_id = payload.get("account", {}).get("id") or conversation.get("account_id")

    if int(account_id or 0) != settings.CHATWOOT_ACCOUNT_ID:
        return False

    sender = payload.get("sender") or conversation.get("meta", {}).get("sender", {})
    phone_number = sender.get("phone_number") or conversation.get("meta", {}).get("sender", {}).get("phone_number")
    if not phone_number and conversation_id:
        try:
            conv_info = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
            if conv_info:
                c_meta = (conv_info.get("payload") or conv_info).get("meta", {})
                phone_number = c_meta.get("sender", {}).get("phone_number")
        except Exception as e:
            logger.error(f"[AiTriageInterceptor] Erro ao buscar telefone da conversa #{conversation_id}: {e}")

    if not phone_number:
        return False

    # Checagem de Whitelist (Piloto Canary P0)
    is_admin = is_admin_phone(phone_number)
    if settings.AI_TRIAGE_WHITELIST_ONLY and not is_admin:
        logger.info(f"[AiTriageInterceptor] Telefone {phone_number} não está na whitelist de administradores. Ignorando interceptação (Typebot ativo).")
        return False

    # Feedback imediato no WhatsApp: ativa indicador "digitando..." para eliminar sensação de latência
    if conversation_id:
        try:
            asyncio.create_task(
                chatwoot_service.toggle_typing_status(
                    conversation_id=conversation_id,
                    typing_status="on",
                    account_id=settings.CHATWOOT_ACCOUNT_ID
                )
            )
        except Exception:
            pass

    content = (payload.get("content") or "").strip()
    contact_name = sender.get("name") or "Cliente WhatsApp"
    contact_email = sender.get("email")

    # Detecção de Anexos e Mensagens de Áudio via AiTriageAttachmentService
    from app.services.central_atendimento.ai_triage_attachment_service import ai_triage_attachment_service
    meta_anexos = ai_triage_attachment_service.extrair_metadados_anexos(payload)
    anexo_tipo = None
    audio_bytes = None
    anexos_documentos = []

    for att in meta_anexos:
        if att["is_audio"] and not audio_bytes:
            anexo_tipo = "audio"
            audio_bytes = await ai_triage_attachment_service.baixar_conteudo_anexo(att)
        elif att["is_documento_ou_imagem"]:
            if not anexo_tipo:
                anexo_tipo = "documento" if att["file_type"] == "file" or att["filename"].endswith(".pdf") else "imagem"
            b = await ai_triage_attachment_service.baixar_conteudo_anexo(att)
            att_copy = dict(att)
            att_copy["bytes_content"] = b
            anexos_documentos.append(att_copy)

    # Recuperar estado de sessão em memória se houver
    agora_ts = time.time()
    digits = re.sub(r'[^0-9]', '', str(phone_number))
    sessao = triage_service._session_states.get(digits) or {}
    anexos_acumulados = (sessao.get("anexos") or []) + anexos_documentos

    # Resolução de histórico de atendimento recente (<24h)
    if not depto_recente:
        depto_recente = payload.get("_depto_recente")
    if depto_recente:
        sessao["depto_recente"] = depto_recente
    elif "depto_recente" in sessao:
        depto_recente = sessao["depto_recente"]

    # 1. Expiração por inatividade (20 minutos)
    if sessao and (agora_ts - sessao.get("updated_at", 0) > 1200):
        sessao = {}
        triage_service._session_states.pop(digits, None)
        anexos_acumulados = anexos_documentos
        depto_recente = None

    # 2. Se a mensagem for uma saudação pura de abertura, força Turno 1
    eh_gatilho_abertura = eh_mensagem_abertura(content)

    ja_saudou = False
    if eh_gatilho_abertura:
        ja_saudou = False
        if sessao:
            sessao["ja_saudou"] = False
    elif conversation_id and sessao.get("conversation_id") == conversation_id and "ja_saudou" in sessao:
        ja_saudou = bool(sessao.get("ja_saudou", False))
    elif conversation_id:
        try:
            from app.core.chatwoot_service import extract_conversations_payload
            msgs_resp = await chatwoot_service._request("GET", f"conversations/{conversation_id}/messages", account_id=settings.CHATWOOT_ACCOUNT_ID)
            payload_msgs = extract_conversations_payload(msgs_resp) if msgs_resp else []
            ja_saudou = verificar_se_ja_saudou_pelo_historico(payload_msgs, agora_ts)
        except Exception as e_hist:
            logger.debug(f"[AiTriageInterceptor] Verificação de histórico de mensagens ignorada: {e_hist}")

    empresa_escolhida_id = sessao.get("empresa_id_escolhida") if sessao else None
    if sessao and sessao.get("stage") == "awaiting_company":
        empresas = sessao.get("empresas", [])
        empresa_encontrada = None
        for idx, emp in enumerate(empresas):
            num_opcao = str(idx + 1)
            if content.strip() == num_opcao or emp.nome_exibicao.lower() in content.lower():
                empresa_encontrada = emp
                empresa_escolhida_id = emp.id
                sessao.pop("stage", None)
                sessao.pop("empresas", None)
                sessao["empresa_id_escolhida"] = emp.id
                sessao["empresa_nome"] = emp.nome_exibicao
                break

        if empresa_encontrada:
            primeiro_nome = contact_name.split()[0] if contact_name and contact_name.lower() not in ("cliente whatsapp", "cliente", "desconhecido") else ""
            saud_nome = f", {primeiro_nome}" if primeiro_nome else ""
            resp_confirmacao = (
                f"Perfeito{saud_nome}! Registrei que o seu atendimento é referente à empresa *{empresa_encontrada.nome_exibicao}*.\n\n"
                f"Como posso te ajudar hoje? Conte-me em poucas palavras o que você precisa."
            )
            sessao["ja_saudou"] = True
            sessao["updated_at"] = agora_ts
            triage_service._session_states[digits] = sessao
            if conversation_id:
                await chatwoot_service.send_message_with_attachments(
                    conversation_id=conversation_id,
                    content=resp_confirmacao,
                    is_private=False,
                    account_id=settings.CHATWOOT_ACCOUNT_ID
                )
                await lifecycle_service.travar_bot_conta_principal(phone_number)
            return True

    logger.info(f"[AiTriageInterceptor] Interceptando mensagem de {phone_number} (Admin={is_admin}, JaSaudou={ja_saudou}, DeptoRecente={depto_recente}, Anexo={anexo_tipo}): '{content}'")

    # Executar triagem com controle de turno delegando para o service
    result = triage_service.processar_triagem(
        db=db,
        telefone=phone_number,
        mensagem=content,
        audio_bytes=audio_bytes,
        anexo_tipo=anexo_tipo,
        empresa_id_escolhida=empresa_escolhida_id,
        ja_saudou=ja_saudou,
        nome_remetente=contact_name,
        anexos=anexos_acumulados,
        depto_recente=depto_recente
    )

    if result.is_reset:
        triage_service._session_states[digits] = {
            "conversation_id": conversation_id,
            "ja_saudou": False,
            "reset_at": agora_ts,
            "updated_at": agora_ts,
            "anexos": []
        }
        if conversation_id:
            await chatwoot_service.send_message_with_attachments(
                conversation_id=conversation_id,
                content=result.resposta_cliente,
                is_private=False,
                account_id=settings.CHATWOOT_ACCOUNT_ID
            )
        return True

    if result.desambiguar_empresas:
        ctx = buscar_contexto_crm(db, phone_number)
        triage_service._session_states[digits] = {
            "conversation_id": conversation_id,
            "ja_saudou": True,
            "stage": "awaiting_company",
            "empresas": ctx.empresas,
            "updated_at": agora_ts,
            "anexos": anexos_acumulados,
            "depto_recente": depto_recente
        }
        if conversation_id:
            await chatwoot_service.send_message_with_attachments(
                conversation_id=conversation_id,
                content=result.resposta_cliente,
                is_private=False,
                account_id=settings.CHATWOOT_ACCOUNT_ID
            )
            await lifecycle_service.travar_bot_conta_principal(phone_number)
        return True

    if result.precisa_fallback_menu:
        triage_service._session_states[digits] = {
            "conversation_id": conversation_id,
            "ja_saudou": True,
            "updated_at": agora_ts,
            "anexos": anexos_acumulados,
            "depto_recente": depto_recente
        }
        if conversation_id:
            await chatwoot_service.send_message_with_attachments(
                conversation_id=conversation_id,
                content=result.resposta_cliente,
                is_private=False,
                account_id=settings.CHATWOOT_ACCOUNT_ID
            )
            await lifecycle_service.travar_bot_conta_principal(phone_number)
        return True

    if result.area_destino:
        if conversation_id and result.resposta_cliente:
            await chatwoot_service.send_message_with_attachments(
                conversation_id=conversation_id,
                content=result.resposta_cliente,
                is_private=False,
                account_id=settings.CHATWOOT_ACCOUNT_ID
            )

        await triage_service.rotear_departamento(
            area_destino=result.area_destino,
            phone_number=phone_number,
            contact_name=contact_name,
            contact_email=contact_email,
            briefing_nota_privada=result.briefing_nota_privada or "",
            resumo_demanda=result.resumo_demanda,
            conversation_id_origem=conversation_id,
            anexos=anexos_acumulados
        )
        triage_service._session_states.pop(digits, None)
        return True

    if conversation_id and result.resposta_cliente:
        logger.info(f"[AiTriageInterceptor] Enviando resposta cordial Concierge para {phone_number} na Conta 1: '{result.resposta_cliente[:80]}...'")
        triage_service._session_states[digits] = {
            "conversation_id": conversation_id,
            "ja_saudou": True,
            "updated_at": agora_ts,
            "anexos": anexos_acumulados,
            "depto_recente": depto_recente
        }
        await chatwoot_service.send_message_with_attachments(
            conversation_id=conversation_id,
            content=result.resposta_cliente,
            is_private=False,
            account_id=settings.CHATWOOT_ACCOUNT_ID
        )
        await lifecycle_service.travar_bot_conta_principal(phone_number)
        return True

    return False
