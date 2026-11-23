"""
Orquestrador Central do Serviço de Sanitização e Auto-Cura de Conversas
Central de Atendimento - Janio Pontes Contabilidade
"""
import logging
from typing import Optional, Dict, Any

from app.core.config import settings
from app.core.chatwoot_service import (
    chatwoot_service,
    extract_phone_from_conversation,
    extract_phone_from_contact_info
)
from app.services.central_atendimento.lifecycle import lifecycle_service
from app.services.central_atendimento.ai_triage_service import ai_triage_service
from .audit import injetar_nota_auditoria

logger = logging.getLogger(__name__)


class ConversationSanitizer:
    """
    Serviço que executa a esteira completa de sanitização de conversas:
    1. Blindagem Anti-Typebot na Conta Principal
    2. Reset da máquina de estados da IA e cache departamental
    3. Normalização de etiquetas de controle
    4. Garantia de status 'open' e preservação de atendente
    5. Injeção de nota interna de auditoria com relatório de ações
    """

    async def sanitizar(
        self,
        account_id: int,
        conversation_id: int,
        admin_nome: str = "Administrador",
        phone_number: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executa a sanitização completa de uma conversa específica no Chatwoot.
        """
        logger.info(f"[SANITIZER] Iniciando sanitização da conversa #{conversation_id} (Conta {account_id}) por {admin_nome}...")

        # 1. Carregar dados da conversa no Chatwoot
        conv_payload = await chatwoot_service._request(
            method="GET",
            endpoint=f"conversations/{conversation_id}",
            account_id=account_id
        )
        conversation = conv_payload.get("payload", conv_payload) if isinstance(conv_payload, dict) else {}

        # 2. Resolução do telefone
        if not phone_number and conversation:
            phone_number = extract_phone_from_conversation(conversation)

        if not phone_number and conversation:
            meta = conversation.get("meta", {}) or {}
            sender = meta.get("sender", {}) or {}
            sender_id = sender.get("id") or conversation.get("contact_inbox", {}).get("contact_id")
            if sender_id:
                contact_res = await chatwoot_service._request(
                    method="GET",
                    endpoint=f"contacts/{sender_id}",
                    account_id=account_id
                )
                if contact_res:
                    contact_data = contact_res.get("payload", contact_res)
                    phone_number = extract_phone_from_contact_info(contact_data)

        digits = "".join(filter(str.isdigit, phone_number)) if phone_number else ""

        # 3. Reset da máquina de estados da IA (Triage)
        ia_resetada = False
        if hasattr(ai_triage_service, "_session_states") and isinstance(ai_triage_service._session_states, dict):
            if digits and digits in ai_triage_service._session_states:
                ai_triage_service._session_states.pop(digits, None)
                ia_resetada = True
            if phone_number and phone_number in ai_triage_service._session_states:
                ai_triage_service._session_states.pop(phone_number, None)
                ia_resetada = True

        # 4. Limpeza do cache de roteamento departamental em memória
        if phone_number:
            chatwoot_service.limpar_ativo_departamento(phone_number)
        if digits:
            chatwoot_service.limpar_ativo_departamento(digits)

        # 5. Blindagem Anti-Typebot na Conta Principal
        bot_travado = False
        if phone_number:
            try:
                bot_travado = await lifecycle_service.travar_bot_conta_principal(phone_number)
            except Exception as e:
                logger.error(f"[SANITIZER ERRO] Falha ao travar bot na conta principal para {phone_number}: {e}")

        # 6. Normalização de etiquetas de controle na conversa atual
        etiquetas_aplicadas = ["sistema", "proativo"]
        try:
            await chatwoot_service.add_conversation_labels(
                conversation_id=conversation_id,
                labels=etiquetas_aplicadas,
                account_id=account_id
            )
        except Exception as e:
            logger.warning(f"[SANITIZER] Falha ao atualizar etiquetas na conversa #{conversation_id}: {e}")

        # 7. Garantia de status 'open' na conversa
        status_atual = conversation.get("status")
        if status_atual != "open":
            try:
                await chatwoot_service.toggle_conversation_status(
                    conversation_id=conversation_id,
                    status="open",
                    account_id=account_id
                )
            except Exception as e:
                logger.warning(f"[SANITIZER] Falha ao alterar status da conversa #{conversation_id} para 'open': {e}")

        # 8. Extrair atendente atual
        meta_assignee = conversation.get("meta", {}).get("assignee", {}) if isinstance(conversation, dict) else {}
        assignee_data = conversation.get("assignee") or meta_assignee or {}
        atendente_nome = assignee_data.get("name") if isinstance(assignee_data, dict) else None

        # 9. Injetar Nota Privada de Auditoria
        detalhes = {
            "phone": phone_number,
            "bot_travado": bot_travado,
            "ia_resetada": ia_resetada,
            "atendente": atendente_nome,
            "account_id": account_id,
            "conversation_id": conversation_id
        }
        await injetar_nota_auditoria(
            account_id=account_id,
            conversation_id=conversation_id,
            admin_nome=admin_nome,
            detalhes=detalhes
        )

        logger.info(f"[SANITIZER SUCESSO] Conversa #{conversation_id} (Conta {account_id}) sanitizada com sucesso por {admin_nome}.")

        return {
            "status": "success",
            "message": "Conversa sanitizada com sucesso.",
            "conversation_id": conversation_id,
            "account_id": account_id,
            "phone": phone_number,
            "bot_travado": bot_travado,
            "ia_resetada": ia_resetada,
            "atendente": atendente_nome
        }


conversation_sanitizer = ConversationSanitizer()
