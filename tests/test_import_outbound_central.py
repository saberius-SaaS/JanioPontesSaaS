import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.models.contato import Contato
from app.models.usuario import Usuario
from app.models.tenant import Tenant
from app.models.base import Base, gerar_uuid

# client é fornecido como fixture pelo conftest.py para garantir override do DB

@pytest.fixture
def db_session_mock(db):
    try:
        if db.bind.dialect.name == "postgresql":
            try:
                db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
            except Exception:
                pass
        Base.metadata.create_all(bind=db.get_bind())
        
        # Buscar tenant existente ou criar um tenant válido
        tenant = db.query(Tenant).first()
        if not tenant:
            tenant = Tenant(
                id=gerar_uuid(),
                razao_social="Tenant Teste Import",
                cnpj="11222333000199",
                ativo=True
            )
            db.add(tenant)
            db.commit()
            db.refresh(tenant)

        # Buscar usuário existente ou criar
        user = db.query(Usuario).filter(Usuario.ativo == True).first()
        if not user:
            user = Usuario(
                id=gerar_uuid(),
                nome="Test Import User",
                email="test_import@janiopontes.com.br",
                nivel="ADMIN",
                ativo=True,
                tenant_id=tenant.id
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            
        yield db
    finally:
        pass


def test_importar_contatos_chatwoot(client, db_session_mock):
    mock_contacts = [
        {
            "id": 9901,
            "name": "Cliente Chatwoot Importado 1",
            "phone_number": "+5534988887777",
            "email": "cw1@teste.com"
        },
        {
            "id": 9902,
            "name": "Cliente Chatwoot Importado 2",
            "phone_number": "+5534977776666",
            "email": "cw2@teste.com"
        }
    ]

    with patch("app.core.chatwoot_service.chatwoot_service.list_all_contacts", new_callable=AsyncMock) as mock_list:
        mock_list.return_value = mock_contacts

        response = client.post("/api/central/contatos/importar-chatwoot")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["criados"] >= 0

        # Verificar se os contatos foram inseridos no banco
        db_session_mock.expire_all()
        ct1 = db_session_mock.query(Contato).filter(Contato.telefone == "+5534988887777").first()
        assert ct1 is not None
        assert ct1.nome == "Cliente Chatwoot Importado 1"


def test_iniciar_conversa_outbound(client, db_session_mock):
    # Testar validação: erro se não passar template_name
    response_no_template = client.post("/api/central/iniciar-conversa", json={
        "area": "COMERCIAL",
        "telefone": "+5534999991111",
        "nome": "Novo Contato Teste",
        "template_name": ""
    })
    assert response_no_template.status_code == 400

    # Testar início de conversa com template válido
    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.get_or_create_contact", new_callable=AsyncMock) as mock_ct, \
         patch("app.core.chatwoot_service.chatwoot_service.get_or_create_conversation", new_callable=AsyncMock) as mock_conv, \
         patch("app.core.chatwoot_service.chatwoot_service.send_template_notification", new_callable=AsyncMock) as mock_send, \
         patch("app.core.chatwoot_service.chatwoot_service.assign_to_default_agent", new_callable=AsyncMock) as mock_assign, \
         patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock) as mock_labels, \
         patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
         patch("app.core.chatwoot_service.chatwoot_service.ensure_main_account_bot_lock", new_callable=AsyncMock) as mock_lock, \
         patch("app.core.chatwoot_service.chatwoot_service.resolve_other_conversations_for_phone", new_callable=AsyncMock) as mock_unisync:

        mock_req.return_value = {"payload": []}
        mock_ct.return_value = 1234
        mock_conv.return_value = 5678
        mock_send.return_value = True
        mock_assign.return_value = True
        mock_labels.return_value = True
        mock_toggle.return_value = True
        mock_lock.return_value = 999
        mock_unisync.return_value = 0

        payload = {
            "area": "COMERCIAL",
            "telefone": "+5534999991111",
            "nome": "Novo Contato Teste",
            "template_name": "atendimento_inicio",
            "template_params": ["Dúvida Comercial"]
        }

        response = client.post("/api/central/iniciar-conversa", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["conversation_id"] == 5678
