import asyncio
import pytest
from unittest.mock import AsyncMock, patch
from fastapi import HTTPException

from app.models.usuario import Usuario
from app.routers.central_atendimento.schemas import IniciarConversaSchema
from app.services.central_atendimento.outbound_service import outbound_service


def test_outbound_service_sem_telefone_lanca_400(db):
    data = IniciarConversaSchema(
        area="FISCAL",
        telefone="",
        template_name="primeiro_contato"
    )
    user = Usuario(email="teste@janiopontes.com.br", nome="Atendente Teste", nivel="ADMIN", ativo=True)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(outbound_service.iniciar_conversa_outbound(data, user, db))

    assert exc.value.status_code == 400
    assert "número de telefone" in exc.value.detail


def test_outbound_service_sem_template_lanca_400(db):
    data = IniciarConversaSchema(
        area="FISCAL",
        telefone="+5534999991234",
        template_name=""
    )
    user = Usuario(email="teste@janiopontes.com.br", nome="Atendente Teste", nivel="ADMIN", ativo=True)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(outbound_service.iniciar_conversa_outbound(data, user, db))

    assert exc.value.status_code == 400
    assert "template aprovado" in exc.value.detail


def test_outbound_service_fluxo_completo_sucesso(db):
    data = IniciarConversaSchema(
        area="PESSOAL",
        telefone="+5534999991234",
        nome="Cliente Teste Silva",
        template_name="primeiro_contato",
        template_params=["Cliente Teste"]
    )
    user = Usuario(email="teste@janiopontes.com.br", nome="Atendente Teste", nivel="ADMIN", ativo=True)

    with patch("app.core.chatwoot_service.chatwoot_service.get_or_create_contact", new_callable=AsyncMock) as mock_ct, \
         patch("app.core.chatwoot_service.chatwoot_service.get_or_create_conversation", new_callable=AsyncMock) as mock_conv, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.garantir_conversa_aberta", new_callable=AsyncMock) as mock_open, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock) as mock_lock, \
         patch("app.core.chatwoot_service.chatwoot_service.send_template_notification", new_callable=AsyncMock) as mock_send:

        mock_ct.return_value = 881
        mock_conv.return_value = 992
        mock_open.return_value = True
        mock_lock.return_value = 101
        mock_send.return_value = True

        res = asyncio.run(outbound_service.iniciar_conversa_outbound(data, user, db))

        assert res["status"] == "success"
        assert res["conversation_id"] == 992
        assert res["account_id"] == 4  # Pessoal
        assert res["contact_id"] == 881

        mock_ct.assert_called_once()
        mock_conv.assert_called_once()
        mock_open.assert_called_once_with(
            conversation_id=992,
            account_id=4,
            agent_id=None,
            agent_email="teste@janiopontes.com.br",
            phone_number="+5534999991234"
        )
        mock_lock.assert_called_once_with(
            phone_number="+5534999991234",
            customer_name="Cliente Teste Silva",
            agent_id=None,
            agent_email="teste@janiopontes.com.br"
        )
        mock_send.assert_called_once()


def test_outbound_service_com_mensagem_direta_sucesso(db):
    data = IniciarConversaSchema(
        area="FISCAL",
        telefone="+5534999991234",
        nome="Cliente Teste Silva",
        mensagem_texto="Olá! Retomando seu atendimento fiscal anterior."
    )
    user = Usuario(email="teste@janiopontes.com.br", nome="Atendente Teste", nivel="ADMIN", ativo=True)

    with patch("app.core.chatwoot_service.chatwoot_service.get_or_create_contact", new_callable=AsyncMock) as mock_ct, \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
         patch("app.core.chatwoot_service.chatwoot_service.get_or_create_conversation", new_callable=AsyncMock) as mock_conv, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.garantir_conversa_aberta", new_callable=AsyncMock) as mock_open, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock) as mock_lock, \
         patch("app.core.chatwoot_service.chatwoot_service.send_message_with_attachments", new_callable=AsyncMock) as mock_send, \
         patch("app.core.chatwoot_service.chatwoot_service.registrar_ativo_departamento") as mock_reg:

        mock_ct.return_value = 881
        mock_inject.return_value = True
        mock_conv.return_value = 992
        mock_open.return_value = True
        mock_lock.return_value = 101
        mock_send.return_value = {"id": 555, "content": "Olá! Retomando seu atendimento fiscal anterior."}

        res = asyncio.run(outbound_service.iniciar_conversa_outbound(data, user, db))

        assert res["status"] == "success"
        assert res["conversation_id"] == 992
        assert res["account_id"] == 5  # Fiscal
        assert "mensagem direta" in res["message"]

        mock_inject.assert_called_once_with(
            inbox_phone_number="+5534331862195",
            customer_phone="+5534999991234",
            customer_name="Cliente Teste Silva",
            content="Atendimento iniciado pela equipe"
        )

        mock_send.assert_called_once_with(
            conversation_id=992,
            content="*Atendente Teste - Fiscal:*\nOlá! Retomando seu atendimento fiscal anterior.",
            is_private=False,
            agent_id=None,
            account_id=5,
            sender_name="Atendente Teste"
        )
        mock_reg.assert_called_once_with("+5534999991234", 5, 992)


def test_send_template_notification_signature_compatibility():
    from app.core.chatwoot_service import chatwoot_service

    with patch.object(chatwoot_service, "send_template_via_meta", new_callable=AsyncMock) as mock_meta, \
         patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as mock_req, \
         patch.object(chatwoot_service, "assign_to_default_agent", new_callable=AsyncMock) as mock_assign, \
         patch.object(chatwoot_service, "add_conversation_labels", new_callable=AsyncMock) as mock_labels:

        mock_meta.return_value = True
        mock_req.return_value = {"id": 123}
        mock_assign.return_value = True
        mock_labels.return_value = True

        res = asyncio.run(chatwoot_service.send_template_notification(
            name="Cliente Teste",
            email="contato@teste.com",
            template_name="primeiro_contato",
            phone_number="+5534999991234",
            template_params=["Param1"],
            agent_id=12,
            agent_email="atendente@janiopontes.com.br",
            agent_name="Atendente",
            account_id=5,
            inbox_id=16,
            contact_id=100,
            conversation_id=200
        ))

        assert res is True
        mock_meta.assert_called_once_with(
            phone_number="+5534999991234",
            template_name="primeiro_contato",
            language="pt_BR",
            body_params=["Param1"],
            button_params=None,
            document_url=None,
            document_filename=None,
            inbox_id=16,
            account_id=5
        )
