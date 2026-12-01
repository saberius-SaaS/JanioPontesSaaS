import pytest
from sqlalchemy import text

from app.models.base import Base, gerar_uuid
from app.models.usuario import Usuario


@pytest.fixture(autouse=True)
def setup_dummy_user(db):
    """Garante que existe ao menos um usuário ativo e as tabelas necessárias no banco."""
    try:
        if db.bind.dialect.name == "postgresql":
            try:
                db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
            except Exception:
                pass
        Base.metadata.create_all(bind=db.get_bind())

        user = db.query(Usuario).filter(Usuario.email == "test_central@saas.com").first()
        if not user:
            user = Usuario(
                id=gerar_uuid(),
                email="test_central@saas.com",
                nome="Atendente Teste Central",
                nivel="ADMIN",
                ativo=True,
                tenant_id=gerar_uuid(),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        else:
            if user.nivel != "ADMIN":
                user.nivel = "ADMIN"
                db.commit()
                db.refresh(user)
        yield user
    finally:
        pass
