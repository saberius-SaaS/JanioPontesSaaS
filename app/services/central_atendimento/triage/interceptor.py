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
    payload_msgs = []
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

    def _identificar_empresa_por_mensagem(texto: str, lista_empresas: list) -> Optional[Any]:
        if not texto or not lista_empresas:
            return None
        raw = texto.strip().lower()
        # 1. Match numérico direto ou com pontuação/prefixos (ex: "1", "1.", "#1", "opcao 1", "opção 1")
        m_num = re.search(r'(?:op[cç][aã]o|empresa|n[ºo#]?)?\s*([1-9])\b', raw)
        if m_num:
            idx = int(m_num.group(1)) - 1
            if 0 <= idx < len(lista_empresas):
                return lista_empresas[idx]

        # 2. Match textual por nome/razão social
        c_norm = re.sub(r'[^\w\s]', ' ', raw).strip()
        c_tokens = [w for w in c_norm.split() if len(w) >= 3 and w not in ("sobre", "empresa", "falar", "quero", "essa", "esse", "qual", "para", "com")]

        for emp in lista_empresas:
            nome_exib = (getattr(emp, "nome_exibicao", "") or "").lower()
            razao = (getattr(emp, "razao_social", "") or "").lower()
            nome_fant = (getattr(emp, "nome_fantasia", "") or "").lower()
            emp_textos = f"{nome_exib} {razao} {nome_fant}"
            emp_norm = re.sub(r'[^\w\s]', ' ', emp_textos)

            if c_norm and (c_norm in emp_norm):
                return emp

            if c_tokens and any(tok in emp_norm.split() for tok in c_tokens):
                return emp

        return None

    empresa_escolhida_id = sessao.get("empresa_id_escolhida") if sessao else None

    # Recuperação resiliente do estado awaiting_company a partir do histórico se a sessão em memória não existir
    aguardando_empresa = bool(sessao and sessao.get("stage") == "awaiting_company")
    empresas_candidatas = (sessao.get("empresas") if sessao else None) or []

    if not aguardando_empresa and not empresa_escolhida_id and payload_msgs:
        # Verifica se a última mensagem do bot solicitou desambiguação de empresas
        idx_desambig = None
        for idx_m in range(len(payload_msgs) - 1, -1, -1):
            m = payload_msgs[idx_m]
            if isinstance(m, dict) and m.get("message_type") in (1, "outgoing") and not m.get("private"):
                c_text = str(m.get("content") or "").lower()
                if "mais de uma empresa" in c_text and "qual dessas empresas" in c_text:
                    ctx_crm = await asyncio.to_thread(buscar_contexto_crm, db, phone_number)
                    if ctx_crm.multiplas_empresas:
                        aguardando_empresa = True
                        empresas_candidatas = ctx_crm.empresas
                        idx_desambig = idx_m
                elif "registrei que o seu atendimento é referente à empresa" in c_text:
                    # Cliente já havia escolhido em turno anterior
                    ctx_crm = await asyncio.to_thread(buscar_contexto_crm, db, phone_number)
                    for e in ctx_crm.empresas:
                        if e.nome_exibicao.lower() in c_text:
                            empresa_escolhida_id = e.id
                            break
                break

        # Recupera anexos enviados pelo cliente logo antes do pedido de desambiguação se a sessão em memória foi perdida
        if aguardando_empresa and not anexos_acumulados and idx_desambig is not None:
            for m_prev in reversed(payload_msgs[:idx_desambig]):
                if not isinstance(m_prev, dict):
                    continue
                if m_prev.get("message_type") in (1, "outgoing") and not m_prev.get("private"):
                    break
                if m_prev.get("message_type") in (0, "incoming"):
                    for att in ai_triage_attachment_service.extrair_metadados_anexos(m_prev):
                        if att.get("is_documento_ou_imagem"):
                            b = await ai_triage_attachment_service.baixar_conteudo_anexo(att)
                            att_copy = dict(att)
                            att_copy["bytes_content"] = b
                            anexos_acumulados.append(att_copy)

    mensagem_pendente_desambig = None
    if aguardando_empresa and empresas_candidatas:
        empresa_encontrada = _identificar_empresa_por_mensagem(content, empresas_candidatas)
        if empresa_encontrada:
            empresa_escolhida_id = empresa_encontrada.id
            mensagem_pendente_desambig = (sessao.get("mensagem_pendente") if sessao else None) or None
            if sessao:
                sessao.pop("stage", None)
                sessao.pop("empresas", None)
                sessao.pop("mensagem_pendente", None)
            else:
                sessao = {}
            sessao["empresa_id_escolhida"] = empresa_encontrada.id
            sessao["empresa_nome"] = empresa_encontrada.nome_exibicao
            sessao["anexos"] = anexos_acumulados

            if not mensagem_pendente_desambig:
                primeiro_nome = contact_name.split()[0] if contact_name and contact_name.lower() not in ("cliente whatsapp", "cliente", "desconhecido") else ""
                saud_nome = f", {primeiro_nome}" if primeiro_nome else ""
                if anexos_acumulados:
                    resp_confirmacao = (
                        f"Perfeito{saud_nome}! Registrei que o seu atendimento é referente à empresa *{empresa_encontrada.nome_exibicao}*.\n\n"
                        f"Recebi o seu documento! Para qual departamento você gostaria de encaminhá-lo ou do que você precisa a respeito dele?"
                    )
                else:
                    resp_confirmacao = (
                        f"Perfeito{saud_nome}! Registrei que o seu atendimento é referente à empresa *{empresa_encontrada.nome_exibicao}*.\n\n"
                        f"Como posso te ajudar hoje? Conte-me em poucas palavras o que você precisa."
                    )
                sessao["ja_saudou"] = True
                sessao["updated_at"] = agora_ts
                triage_service._session_states[digits] = sessao
                if hasattr(db, "close"):
                    db.close()
                if conversation_id:
                    await chatwoot_service.send_message_with_attachments(
                        conversation_id=conversation_id,
                        content=resp_confirmacao,
                        is_private=False,
                        account_id=settings.CHATWOOT_ACCOUNT_ID
                    )
                    await lifecycle_service.travar_bot_conta_principal(phone_number)
                return True

            # Se havia uma mensagem de demanda pendente enviada antes da desambiguação, segue para triagem com ela
            content = mensagem_pendente_desambig
            ja_saudou = True
            if not anexo_tipo and anexos_acumulados:
                primeiro_anexo = anexos_acumulados[0]
                anexo_tipo = "documento" if primeiro_anexo.get("file_type") == "file" or str(primeiro_anexo.get("filename", "")).endswith(".pdf") else "imagem"

    logger.info(f"[AiTriageInterceptor] Interceptando mensagem de {phone_number} (Admin={is_admin}, JaSaudou={ja_saudou}, DeptoRecente={depto_recente}, Anexo={anexo_tipo}): '{content}'")

    # Executar triagem com controle de turno em threadpool para não bloquear o event loop (DB + Gemini síncrono)
    result = await asyncio.to_thread(
        triage_service.processar_triagem,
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

    if result.desambiguar_empresas:
        ctx = await asyncio.to_thread(buscar_contexto_crm, db, phone_number)
        if hasattr(db, "close"):
            db.close()
        msg_pendente = content if (content and not eh_gatilho_abertura) else None
        triage_service._session_states[digits] = {
            "conversation_id": conversation_id,
            "ja_saudou": True,
            "stage": "awaiting_company",
            "empresas": ctx.empresas,
            "updated_at": agora_ts,
            "anexos": anexos_acumulados,
            "depto_recente": depto_recente,
            "mensagem_pendente": msg_pendente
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

    if hasattr(db, "close"):
        db.close()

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
            "empresa_id_escolhida": empresa_escolhida_id or (sessao.get("empresa_id_escolhida") if sessao else None),
            "empresa_nome": (sessao.get("empresa_nome") if sessao else None),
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
