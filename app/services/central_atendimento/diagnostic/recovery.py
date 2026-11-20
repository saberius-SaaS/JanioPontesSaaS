import logging
from typing import Optional, Dict, Any
from fastapi import HTTPException

from app.core.chatwoot_service import chatwoot_service
from app.models.usuario import Usuario
from app.services.central_atendimento.lifecycle import lifecycle_service
from app.services.central_atendimento.helpers import (
    _is_opcao_triagem,
    format_relayed_message_content,
)
from ._common import (
    _format_timestamp_br,
    _obter_area_e_inbox_por_account,
    extrair_dados_cliente,
)

logger = logging.getLogger(__name__)


class DiagnosticRecoveryMixin:
    """
    Sub-módulo de execução de ações corretivas, sincronização contextual e recuperação ativa.
    """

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
        area_key, area_nome, dept_inbox_phone = _obter_area_e_inbox_por_account(account_id)

        # 1. Obter conversa do setor
        sector_conv_res = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
        if not sector_conv_res:
            raise HTTPException(status_code=404, detail=f"Conversa #{conversation_id} não encontrada na Conta #{account_id}.")

        s_dict = sector_conv_res.get("payload") if isinstance(sector_conv_res, dict) and "payload" in sector_conv_res else sector_conv_res
        if not isinstance(s_dict, dict):
            s_dict = {}

        phone, client_name = await extrair_dados_cliente(s_dict, account_id)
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
