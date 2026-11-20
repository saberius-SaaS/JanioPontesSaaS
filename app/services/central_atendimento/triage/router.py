"""
Roteamento Departamental Interno e Sincronização Chatwoot/Meta
Central de Atendimento - Janio Pontes Contabilidade
"""
import logging
from typing import Optional, List, Dict, Any

from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service
from app.services.central_atendimento.lifecycle import lifecycle_service
from .rules import MATRIZ_DEPARTAMENTOS, is_admin_phone

logger = logging.getLogger(__name__)


async def rotear_departamento(
    area_destino: str,
    phone_number: str,
    contact_name: str,
    contact_email: Optional[str],
    briefing_nota_privada: str,
    resumo_demanda: str,
    conversation_id_origem: int,
    anexos: Optional[List[Dict[str, Any]]] = None
) -> bool:
    """
    Executa o roteamento interno VIP:
    1. Sincroniza/cria o contato na conta de destino.
    2. Cria/obtém a conversa na conta de destino.
    3. Anexa o Briefing VIP como Nota Privada (private=True).
    4. Garante que a nova conversa está ABERTA.
    5. Injeta no Meta Webhook (janela 24h aberta para a equipe responder).
    6. Registra no cache de departamento ativo.
    7. Encerra a conversa de triagem na Conta 1 (status resolved).
    """
    if area_destino not in MATRIZ_DEPARTAMENTOS:
        logger.error(f"[AiTriageRouter] Área de destino inválida: {area_destino}")
        return False

    dept_info = MATRIZ_DEPARTAMENTOS[area_destino]
    meta_account_id = dept_info["conta_id"]
    meta_inbox_id = dept_info["inbox_id"]
    target_inbox_phone = dept_info["telefone_meta"]

    logger.info(f"[AiTriageRouter] Roteando {phone_number} para Área {area_destino} (Conta #{meta_account_id})...")

    # 1. Contato na conta de destino
    new_contact_id = await chatwoot_service.get_or_create_contact(
        name=contact_name or "Cliente WhatsApp",
        email=contact_email or "",
        phone_number=phone_number,
        account_id=meta_account_id,
        inbox_id=meta_inbox_id
    )
    if not new_contact_id:
        logger.error(f"[AiTriageRouter] Falha ao obter/criar contato na Conta #{meta_account_id}")
        return False

    # 2. Conversa na conta de destino
    new_conv_id = await chatwoot_service.get_or_create_conversation(
        contact_id=new_contact_id,
        account_id=meta_account_id,
        inbox_id=meta_inbox_id
    )
    if not new_conv_id:
        logger.error(f"[AiTriageRouter] Falha ao obter/criar conversa na Conta #{meta_account_id}")
        return False

    # 3. Anexar Briefing VIP como Nota Privada visível à equipe
    if briefing_nota_privada:
        try:
            await chatwoot_service._request(
                method="POST",
                endpoint=f"conversations/{new_conv_id}/messages",
                data={
                    "content": briefing_nota_privada,
                    "message_type": "outgoing",
                    "private": True
                },
                account_id=meta_account_id
            )
        except Exception as e:
            logger.error(f"[AiTriageRouter] Erro ao injetar nota privada no depto #{meta_account_id}: {e}")

    # 3.1 Preservar e injetar anexos do cliente na conversa do departamento
    if anexos:
        try:
            from app.services.central_atendimento.ai_triage_attachment_service import ai_triage_attachment_service
            await ai_triage_attachment_service.repassar_anexos_para_conversa(
                conversation_id=new_conv_id,
                account_id=meta_account_id,
                anexos=anexos
            )
        except Exception as e_att:
            logger.error(f"[AiTriageRouter] Erro ao repassar anexos para conv #{new_conv_id}: {e_att}")

    # 4. Garantir status open
    await lifecycle_service.garantir_conversa_aberta(
        conversation_id=new_conv_id,
        account_id=meta_account_id,
        phone_number=phone_number
    )

    # 5. Injetar no Meta Webhook (Janela 24h aberta)
    msg_demanda = f"Atendimento triado via IA: {resumo_demanda}"
    await chatwoot_service.inject_incoming_whatsapp_message(
        inbox_phone_number=target_inbox_phone,
        customer_phone=phone_number,
        customer_name=contact_name or "Cliente WhatsApp",
        content=msg_demanda
    )

    # 6. Registrar cache de departamento ativo
    chatwoot_service.registrar_ativo_departamento(phone_number, meta_account_id, new_conv_id)

    # 7. Tratamento da conversa de triagem na Conta 1
    if conversation_id_origem:
        try:
            if is_admin_phone(phone_number):
                await lifecycle_service.travar_bot_conta_principal(phone_number)
            else:
                await chatwoot_service.toggle_conversation_status(
                    conversation_id_origem,
                    status="resolved",
                    account_id=settings.CHATWOOT_ACCOUNT_ID
                )
            await chatwoot_service.add_conversation_labels(
                conversation_id_origem,
                [f"triado_{area_destino.lower()}"],
                account_id=settings.CHATWOOT_ACCOUNT_ID
            )
        except Exception as e:
            logger.warning(f"[AiTriageRouter] Erro ao tratar conversa #{conversation_id_origem} na Conta 1: {e}")

    logger.info(f"[AiTriageRouter] Roteamento para {area_destino} (Conta #{meta_account_id}, Conv #{new_conv_id}) concluído com sucesso!")
    return True
