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
