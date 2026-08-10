import uuid
from app.models.cliente import Cliente
from app.models.tarefa import Tarefa

def test_diagnostico_page_loads(client):
    response = client.get("/ferramentas/diagnostico")
    assert response.status_code == 200

def test_diagnostico_cliente_loads(client, db):
    fixed_tenant_id = uuid.uuid4()
    
    from app.api.deps import require_login
    from app.models.usuario import Usuario
    
    def mock_require_login():
        return Usuario(
            id=uuid.uuid4(),
            tenant_id=fixed_tenant_id,
            email="test@janiopontes.com.br",
            nome="Test User",
            ativo=True,
            nivel="ADMIN"
        )
    
    client.app.dependency_overrides[require_login] = mock_require_login

    cli = Cliente(
        id=uuid.uuid4(),
        tenant_id=fixed_tenant_id,
        cliente="Cliente Teste Diagnostico",
        status="ATIVO",
        regime="SIMPLES NACIONAL",
        perfis_ativos="GLOBAL",
        excecoes=""
    )
    db.add(cli)
    db.commit()

    response = client.get(f"/ferramentas/diagnostico/cliente/{cli.id}?mes_ref=08/2026")
    assert response.status_code == 200
    assert str(cli.id) in response.text
