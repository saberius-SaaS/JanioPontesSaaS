import re
import logging
from typing import Optional, Dict, Any
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service
from app.models.contato import Contato
from app.models.usuario import Usuario
from app.schemas.central_atendimento import IniciarConversaSchema
from .helpers import _obter_contas_permitidas_usuario, formatar_mensagem_com_atendente
from .lifecycle import lifecycle_service

logger = logging.getLogger(__name__)


class OutboundService:
    """
    Serviço responsável pela abertura ativa de novas conversas iniciadas pelo time (Outbound),
    garantindo envio de templates oficiais da Meta e bloqueio automático do Typebot.
    """

    async def iniciar_conversa_outbound(
        self,
        data: IniciarConversaSchema,
        user: Optional[Usuario],
        db: Session
    ) -> Dict[str, Any]:
        """
        Executa o fluxo completo de abertura de conversa outbound:
        1. Validação de permissões e resolução de Conta/Inbox de destino.
        2. Obtenção/criação do contato no Chatwoot.
        3. Abertura da conversa com status 'open' e etiquetas de controle.
        4. Acionamento da trava anti-Typebot na Conta 1 (Principal).
        5. Disparo do Template aprovado pelo WhatsApp.
        """
        contas = _obter_contas_permitidas_usuario(user, db)

        area_key = data.area.upper().strip() if data.area else "DIRETORIA"
        if area_key not in contas:
            target_account = list(contas.values())[0] if contas else settings.CHATWOOT_ACCOUNT_ID
        else:
            target_account = contas[area_key]

        target_inbox = settings.CHATWOOT_AREA_INBOXES.get(area_key) or settings.CHATWOOT_INBOX_ID

        nome_target = data.nome or "Cliente/Contato"
        phone_target = data.telefone
        email_target = None

        if data.contato_id:
            ct = db.query(Contato).filter(Contato.id == data.contato_id).first()
            if ct:
                nome_target = ct.nome
                phone_target = ct.telefone
                email_target = ct.email

        if not phone_target:
            raise HTTPException(status_code=400, detail="É necessário informar um número de telefone ou selecionar um contato válido.")

        tem_texto = bool(data.mensagem_texto and data.mensagem_texto.strip())
        if not tem_texto and not data.template_name:
            raise HTTPException(
                status_code=400,
                detail="É necessário fornecer uma mensagem de texto (para janela aberta) ou selecionar um template aprovado do WhatsApp."
            )

        clean_digits = re.sub(r'[^0-9]', '', phone_target)
        email_fallback = email_target or f"contato_{clean_digits}@janiopontes.com.br"

        # 1. Obter ou criar contato na conta de atendimento de destino
        contact_id = await chatwoot_service.get_or_create_contact(
            name=nome_target,
            email=email_fallback,
            phone_number=phone_target,
            account_id=target_account,
            inbox_id=target_inbox
        )
        if not contact_id:
            raise HTTPException(status_code=500, detail="Falha ao sincronizar/criar contato na conta de atendimento.")

        # Se for envio de mensagem direta (janela de 24h Meta ativa), injeta webhook incoming
        # na caixa do departamento de destino para que o Chatwoot ative can_reply: True
        # e libere o envio do texto comum pelo canal WhatsApp
        if tem_texto:
            target_inbox_phone = settings.CHATWOOT_AREA_INBOX_PHONES.get(area_key, "+553433186219")
            await chatwoot_service.inject_incoming_whatsapp_message(
                inbox_phone_number=target_inbox_phone,
                customer_phone=phone_target,
                customer_name=nome_target,
                content="Atendimento iniciado pela equipe"
            )
            import asyncio
            await asyncio.sleep(0.3)

        # 2. Obter ou abrir conversa na conta de destino
        conversation_id = await chatwoot_service.get_or_create_conversation(
            contact_id=contact_id,
            account_id=target_account,
            inbox_id=target_inbox
        )
        if not conversation_id:
            raise HTTPException(status_code=500, detail="Falha ao abrir nova conversa no canal de atendimento.")

        user_email = user.email if user else None
        user_nome = user.nome if user else "Atendente"

        agent_id_destino = await chatwoot_service.get_agent_by_email(
            email=user_email,
            user_name=user_nome,
            account_id=target_account
        )
        agent_id_conta1 = await chatwoot_service.get_agent_by_email(
            email=user_email,
            user_name=user_nome,
            account_id=settings.CHATWOOT_ACCOUNT_ID
        )

        # 3. Garantir status 'open', atribuição e etiquetas anti-bot na conta de destino (encerrando conversas anteriores)
        await lifecycle_service.garantir_conversa_aberta(
            conversation_id=conversation_id,
            account_id=target_account,
            agent_id=agent_id_destino,
            agent_email=user_email,
            phone_number=phone_target
        )

        # 4. Travar o Typebot na Conta 1 (Principal) para impedir que respostas acionem o bot
        await lifecycle_service.travar_bot_conta_principal(
            phone_number=phone_target,
            customer_name=nome_target,
            agent_id=agent_id_conta1,
            agent_email=user_email
        )

        # 5. Enviar mensagem direta (se janela aberta) ou template aprovado WhatsApp
        if tem_texto:
            texto_formatado = formatar_mensagem_com_atendente(
                content=data.mensagem_texto.strip(),
                user=user,
                account_id=target_account,
                area=data.area
            )
            msg_res = await chatwoot_service.send_message_with_attachments(
                conversation_id=conversation_id,
                content=texto_formatado,
                is_private=False,
                agent_id=agent_id_destino,
                account_id=target_account,
                sender_name=user_nome
            )
            if not msg_res or not msg_res.get("id"):
                raise HTTPException(status_code=500, detail="Falha ao despachar mensagem direta no canal de atendimento.")

            # Registrar departamento ativo para que respostas futuras não caiam na triagem do bot
            chatwoot_service.registrar_ativo_departamento(phone_target, target_account, conversation_id)

            return {
                "status": "success",
                "message": "Conversa iniciada com sucesso via mensagem direta.",
                "conversation_id": conversation_id,
                "account_id": target_account,
                "contact_id": contact_id
            }

        params_envio = data.template_params or []
        if not params_envio or not any(str(p).strip() for p in params_envio):
            params_envio = [nome_target]

        enviado = await chatwoot_service.send_template_notification(
            name=nome_target,
            email=email_fallback,
            template_name=data.template_name,
            phone_number=phone_target,
            template_params=params_envio,
            agent_id=agent_id_destino,
            agent_email=user_email,
            agent_name=user_nome,
            account_id=target_account,
            inbox_id=target_inbox,
            contact_id=contact_id,
            conversation_id=conversation_id
        )

        if not enviado:
            logger.warning(f"[OUTBOUND] O template '{data.template_name}' pode ter falhado no disparo Meta, mas a conversa #{conversation_id} foi iniciada.")

        # Registrar departamento ativo para que respostas ao template não caiam na triagem do bot
        chatwoot_service.registrar_ativo_departamento(phone_target, target_account, conversation_id)

        return {
            "status": "success",
            "message": f"Conversa iniciada com sucesso via template '{data.template_name}'.",
            "conversation_id": conversation_id,
            "account_id": target_account,
            "contact_id": contact_id
        }


outbound_service = OutboundService()
