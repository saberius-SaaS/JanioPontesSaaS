import os
os.environ["TESTING"] = "true"
os.environ["EMAIL_MODE"] = "mock"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import uuid

from app.main import app
from app.database import get_db
from app.models.base import Base

# Utiliza banco em memória do SQLite para rodar os testes rapidamente.
# StaticPool + check_same_thread=False garante que todas as conexões
# compartilhem o mesmo banco em memória (evita problema de tabelas não encontradas).
SQLALCHEMY_DATABASE_URL = "sqlite://"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

from unittest.mock import AsyncMock, patch

@pytest.fixture(scope="session", autouse=True)
def setup_database():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)

@pytest.fixture(autouse=True)
def guardiao_bloqueio_requisicoes_http_reais():
    """
    GUARDIÃO GLOBAL DE REDE (P0):
    Proíbe e intercepta por padrão chamadas de rede HTTP externas para o Chatwoot/Meta API
    durante a execução de qualquer teste automatizado, prevenindo timeouts de rede e garantindo <500ms.
    """
    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as default_req, \
         patch("app.core.chatwoot_service.chatwoot_service.send_message_with_attachments", new_callable=AsyncMock) as default_send_msg, \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as default_inject, \
         patch("app.services.central_atendimento.ai_triage_service.ai_triage_service._get_gemini_model", return_value=None), \
         patch("app.core.storage_service.storage_service.download_file_bytes", return_value=None):
        default_req.return_value = {"payload": []}
        default_send_msg.return_value = {"id": 123}
        default_inject.return_value = True
        yield default_req

@pytest.fixture
def db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()

from app.api.deps import require_login, verify_scheduler_key
from app.models.usuario import Usuario

@pytest.fixture
def client(db):
    def override_get_db():
        try:
            yield db
        finally:
            pass
            
    def override_require_login():
        return Usuario(
            id=uuid.uuid4(),
            tenant_id=uuid.uuid4(),
            email="test@janiopontes.com.br",
            nome="Test User",
            ativo=True,
            nivel="ADMIN"
        )
        
    def override_verify_scheduler_key():
        return True
    
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_login] = override_require_login
    app.dependency_overrides[verify_scheduler_key] = override_verify_scheduler_key
    
    yield TestClient(app)
    
    del app.dependency_overrides[get_db]
    del app.dependency_overrides[require_login]
    del app.dependency_overrides[verify_scheduler_key]
