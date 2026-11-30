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
from .healing import curar_e_sincronizar_janela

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

        # 8. Extrair atendente e nome do cliente
        meta = conversation.get("meta", {}) if isinstance(conversation, dict) else {}
        meta_assignee = meta.get("assignee", {}) if isinstance(meta, dict) else {}
        assignee_data = conversation.get("assignee") or meta_assignee or {}
        atendente_nome = assignee_data.get("name") if isinstance(assignee_data, dict) else None
        client_name = meta.get("sender", {}).get("name") if isinstance(meta, dict) else None

        # 9. Auto-Cura de Janela 24h e Sincronização Ativa de Mensagens Retidas
        healing_res = await curar_e_sincronizar_janela(
            account_id=account_id,
            conversation_id=conversation_id,
            phone_number=phone_number,
            client_name=client_name
        )

        # 10. Injetar Nota Privada de Auditoria
        detalhes = {
            "phone": phone_number,
            "bot_travado": bot_travado,
            "ia_resetada": ia_resetada,
            "atendente": atendente_nome,
            "account_id": account_id,
            "conversation_id": conversation_id,
            "sincronizadas": healing_res.get("sincronizadas", 0),
            "janela_reativada": healing_res.get("janela_reativada", False)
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
            "atendente": atendente_nome,
            "sincronizadas": healing_res.get("sincronizadas", 0),
            "janela_reativada": healing_res.get("janela_reativada", False)
        }

    async def sanitizar_por_telefone(
        self,
        phone_number: str,
        admin_nome: str = "Administrador",
        target_area: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executa a sanitização de um contato/número específico quando a conversa não está visível:
        1. Formata e normaliza o número do telefone
        2. Neutraliza o Typebot na Conta Principal
        3. Limpa o estado da IA e o cache departamental
        4. Varre as contas setoriais em busca de conversas
        5. Reabre como 'open', normaliza etiquetas e registra auditoria
        """
        digits = "".join(filter(str.isdigit, phone_number))
        if not digits or len(digits) < 8:
            return {
                "status": "error",
                "message": f"Número de telefone inválido: '{phone_number}'."
            }

        if not phone_number.startswith("+"):
            phone_formatted = f"+55{digits}" if not digits.startswith("55") else f"+{digits}"
        else:
            phone_formatted = phone_number

        logger.info(f"[SANITIZER TELEFONE] Iniciando sanitização para {phone_formatted} por {admin_nome}...")

        # 1. Reset da máquina de estados da IA
        ia_resetada = False
        if hasattr(ai_triage_service, "_session_states") and isinstance(ai_triage_service._session_states, dict):
            chave_com_55 = f"55{digits}" if not digits.startswith("55") else digits
            chave_sem_55 = digits[2:] if digits.startswith("55") else digits
            variacoes = {digits, phone_formatted, chave_com_55, chave_sem_55}
            for v in variacoes:
                if v and v in ai_triage_service._session_states:
                    ai_triage_service._session_states.pop(v, None)
                    ia_resetada = True

        # 2. Limpeza do cache departamental
        chatwoot_service.limpar_ativo_departamento(phone_formatted)
        chatwoot_service.limpar_ativo_departamento(digits)

        # 3. Trava anti-bot na Conta Principal
        bot_travado = False
        try:
            bot_travado = await lifecycle_service.travar_bot_conta_principal(phone_formatted)
        except Exception as e:
            logger.error(f"[SANITIZER TELEFONE ERRO] Falha ao travar bot na Conta 1: {e}")

        # 4. Determinar conta de destino se fornecida
        target_account_id = None
        target_inbox_id = None
        if target_area:
            area_upper = target_area.upper().strip()
            if area_upper in settings.CHATWOOT_AREA_ACCOUNTS:
                target_account_id = settings.CHATWOOT_AREA_ACCOUNTS[area_upper]
                target_inbox_id = settings.CHATWOOT_AREA_INBOXES.get(area_upper)

        # 5. Varrer contas do Chatwoot procurando conversas do contato
        contas_para_varrer = list(settings.CHATWOOT_AREA_ACCOUNTS.values())
        if settings.CHATWOOT_ACCOUNT_ID not in contas_para_varrer:
            contas_para_varrer.insert(0, settings.CHATWOOT_ACCOUNT_ID)

        conversas_afetadas = []
        for acc_id in contas_para_varrer:
            # Se target_account_id foi especificado, varre apenas a conta alvo.
            # Se NÃO foi especificado, varre EXCLUSIVAMENTE a Conta Principal para não reabrir históricos concluídos de outros setores!
            if target_account_id and acc_id != target_account_id:
                continue
            if not target_account_id and acc_id != settings.CHATWOOT_ACCOUNT_ID:
                continue

            try:
                search_res = await chatwoot_service._request(
                    method="GET",
                    endpoint=f"contacts/search?q={digits}",
                    account_id=acc_id
                )
                if isinstance(search_res, dict):
                    contacts = search_res.get("payload", search_res)
                elif isinstance(search_res, list):
                    contacts = search_res
                else:
                    contacts = []

                if isinstance(contacts, list) and contacts:
                    contact_id = contacts[0].get("id")
                    if contact_id:
                        convs_res = await chatwoot_service._request(
                            method="GET",
                            endpoint=f"contacts/{contact_id}/conversations",
                            account_id=acc_id
                        )
                        if isinstance(convs_res, dict):
                            conv_list = convs_res.get("payload", convs_res)
                        elif isinstance(convs_res, list):
                            conv_list = convs_res
                        else:
                            conv_list = []

                        if isinstance(conv_list, list) and conv_list:
                            # Reabre exclusivamente a conversa mais recente da conta selecionada
                            sorted_convs = sorted(conv_list, key=lambda c: c.get("id", 0), reverse=True)
                            alvo_conv = sorted_convs[0]
                            cid = alvo_conv.get("id")
                            if cid:
                                await chatwoot_service.toggle_conversation_status(cid, "open", account_id=acc_id)
                                await chatwoot_service.add_conversation_labels(cid, ["sistema", "proativo"], account_id=acc_id)
                                healing_tel = await curar_e_sincronizar_janela(
                                    account_id=acc_id,
                                    conversation_id=cid,
                                    phone_number=phone_formatted,
                                    client_name=f"Cliente {digits[-4:]}"
                                )
                                await injetar_nota_auditoria(
                                    account_id=acc_id,
                                    conversation_id=cid,
                                    admin_nome=admin_nome,
                                    detalhes={
                                        "phone": phone_formatted,
                                        "bot_travado": bot_travado,
                                        "ia_resetada": ia_resetada,
                                        "conversation_id": cid,
                                        "account_id": acc_id,
                                        "sincronizadas": healing_tel.get("sincronizadas", 0),
                                        "janela_reativada": healing_tel.get("janela_reativada", False)
                                    }
                                )
                                conversas_afetadas.append({"account_id": acc_id, "conversation_id": cid})
            except Exception as e:
                logger.warning(f"[SANITIZER TELEFONE] Aviso ao varrer conta #{acc_id}: {e}")

        # 6. Se não encontrou conversa e o admin especificou uma área alvo, cria a conversa lá
        if not conversas_afetadas and target_account_id and target_inbox_id:
            try:
                new_contact_id = await chatwoot_service.get_or_create_contact(
                    name=f"Cliente {digits[-4:]}",
                    email=None,
                    phone_number=phone_formatted,
                    account_id=target_account_id,
                    inbox_id=target_inbox_id
                )
                if new_contact_id:
                    new_conv_id = await chatwoot_service.get_or_create_conversation(
                        contact_id=new_contact_id,
                        account_id=target_account_id,
                        inbox_id=target_inbox_id
                    )
                    if new_conv_id:
                        await chatwoot_service.add_conversation_labels(new_conv_id, ["sistema", "proativo"], account_id=target_account_id)
                        await injetar_nota_auditoria(
                            account_id=target_account_id,
                            conversation_id=new_conv_id,
                            admin_nome=admin_nome,
                            detalhes={
                                "phone": phone_formatted,
                                "bot_travado": bot_travado,
                                "ia_resetada": ia_resetada,
                                "conversation_id": new_conv_id,
                                "account_id": target_account_id
                            }
                        )
                        conversas_afetadas.append({"account_id": target_account_id, "conversation_id": new_conv_id})
            except Exception as e:
                logger.error(f"[SANITIZER TELEFONE ERRO] Falha ao criar conversa na conta alvo: {e}")

        msg = f"Telefone {phone_formatted} sanitizado com sucesso."
        if conversas_afetadas:
            msg += f" {len(conversas_afetadas)} conversa(s) normalizada(s) e reaberta(s)."
        else:
            msg += " Travas de bot e sessão de IA neutralizadas com sucesso."

        return {
            "status": "success",
            "message": msg,
            "phone": phone_formatted,
            "bot_travado": bot_travado,
            "ia_resetada": ia_resetada,
            "conversas_afetadas": conversas_afetadas
        }


conversation_sanitizer = ConversationSanitizer()
