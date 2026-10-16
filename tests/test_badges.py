import uuid
from datetime import datetime, timezone
import pytest

from app.models.tarefa import Solicitacao, Protocolo, Tarefa
from app.models.cliente import Cliente
from app.models.usuario import Usuario
from app.api.deps import require_login
from app.main import app


def test_api_badges_endpoint_basic(client):
    response = client.get("/api/badges")
    assert response.status_code == 200
    data = response.json()
    assert "revisoes" in data
    assert "solicitacoes" in data
    assert "protocolos" in data
    assert "equipe" in data
    assert "comunicacoes" in data


def test_api_badges_counts_solicitacoes_and_protocolos(client, db):
    fixed_tenant_id = uuid.uuid4()
    mock_user = Usuario(
        id=uuid.uuid4(),
        tenant_id=fixed_tenant_id,
        email="badge_tester@janiopontes.com.br",
        nome="Badge Tester",
        ativo=True,
        nivel="ADMIN"
    )
    old_override = app.dependency_overrides.get(require_login)
    app.dependency_overrides[require_login] = lambda: mock_user

    cliente = None
    solicitacao = None
    protocolo = None
    try:
        # Cria Cliente
        cliente = Cliente(
            id=uuid.uuid4(),
            tenant_id=fixed_tenant_id,
            cliente="Cliente Teste Badges",
            cnpj="99.999.999/0001-99",
            status="ATIVO"
        )
        db.add(cliente)

        # Cria Solicitacao Pendente
        solicitacao = Solicitacao(
            id=uuid.uuid4(),
            tenant_id=fixed_tenant_id,
            data=datetime.now(timezone.utc),
            cliente_id=cliente.id,
            pedido="Extrato Bancário",
            status="PENDENTE"
        )
        db.add(solicitacao)

        # Cria Protocolo Pendente de Leitura
        protocolo = Protocolo(
            id=uuid.uuid4(),
            tenant_id=fixed_tenant_id,
            data=datetime.now(timezone.utc),
            cliente="Cliente Teste Badges",
            cliente_id=cliente.id,
            protocolo=f"PRT-{uuid.uuid4().hex[:6].upper()}",
            obrigacao="DAS Simples",
            email="cliente@teste.com",
            status_envio="ENVIADO",
            acao="ENVIAR",
            link_arquivo="https://storage.googleapis.com/arquivo.pdf",
            conf_recto=None
        )
        db.add(protocolo)
        db.commit()

        response = client.get("/api/badges")
        assert response.status_code == 200
        data = response.json()
        assert data["solicitacoes"] == 1
        assert data["protocolos"] == 1
    finally:
        if old_override:
            app.dependency_overrides[require_login] = old_override
        else:
            app.dependency_overrides.pop(require_login, None)
        if protocolo:
            db.delete(protocolo)
        if solicitacao:
            db.delete(solicitacao)
        if cliente:
            db.delete(cliente)
        db.commit()
