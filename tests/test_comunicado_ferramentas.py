import uuid
import asyncio
from unittest.mock import AsyncMock, patch

from app.models.cliente import Cliente
from app.models.usuario import Usuario
from app.api.deps import require_login
from app.routers.ferramentas import _disparar_comunicado_background
from app.core.email_service import email_service


def test_trigger_comunicado_redirect_e_background(client, db):
    fixed_tenant_id = uuid.uuid4()

    def mock_require_login():
        return Usuario(
            id=uuid.uuid4(),
            tenant_id=fixed_tenant_id,
            email="admin@janiopontes.com.br",
            nome="Admin Test",
            ativo=True,
            nivel="ADMIN"
        )

    client.app.dependency_overrides[require_login] = mock_require_login

    # Cadastra clientes com emails, incluindo duplicatas e múltiplos emails separados por vírgula
    cli1 = Cliente(
        id=uuid.uuid4(),
        tenant_id=fixed_tenant_id,
        cliente="Empresa A",
        email="contato@empresa.com",
        status="ATIVO",
        regime="SIMPLES NACIONAL"
    )
    cli2 = Cliente(
        id=uuid.uuid4(),
        tenant_id=fixed_tenant_id,
        cliente="Empresa B",
        email="contato@empresa.com, financeiro@empresa.com",  # Contém duplicata de contato@empresa.com
        status="ATIVO",
        regime="SIMPLES NACIONAL"
    )
    cli3 = Cliente(
        id=uuid.uuid4(),
        tenant_id=fixed_tenant_id,
        cliente="Empresa C Inativa",
        email="inativo@empresa.com",
        status="INATIVO",
        regime="SIMPLES NACIONAL"
    )
    db.add_all([cli1, cli2, cli3])
    db.commit()

    with patch.object(email_service, "enviar_email", new_callable=AsyncMock) as mock_enviar:
        mock_enviar.return_value = True

        response = client.post(
            "/ferramentas/comunicado",
            data={
                "assunto": "Aviso Teste",
                "mensagem": "Corpo da mensagem teste",
                "alvo": "TODOS",
                "tipo": "texto"
            },
            follow_redirects=False
        )

        assert response.status_code == 303
        assert "status=enviando" in response.headers["location"]
        # Devem ser 2 emails únicos: contato@empresa.com e financeiro@empresa.com
        assert "total=2" in response.headers["location"]


def test_disparar_comunicado_background_execucao():
    destinatarios = ["teste1@empresa.com", "teste2@empresa.com"]
    assunto = "Teste Assunto"
    corpo = "<p>Teste</p>"

    with patch.object(email_service, "enviar_email", new_callable=AsyncMock) as mock_enviar:
        mock_enviar.return_value = True

        asyncio.run(
            _disparar_comunicado_background(
                destinatarios=destinatarios,
                assunto=assunto,
                corpo=corpo,
                imagens_inline=None,
                remetente_nome="Admin Test"
            )
        )

        assert mock_enviar.await_count == 2
