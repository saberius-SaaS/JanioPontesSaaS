import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.database import get_db, engine
from app.models.usuario import Usuario
from app.models.cliente import Cliente
from app.models.contato import Contato
from app.models.base import Base, gerar_uuid

# client é fornecido como fixture pelo conftest.py


@pytest.fixture(autouse=True)
def setup_dummy_user_and_tables(db):
    """Garante que existem as tabelas necessárias e RLS desativado para os testes."""
    try:
        if db.bind.dialect.name == "postgresql":
            try:
                db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
            except Exception:
                pass

        user = db.query(Usuario).filter(Usuario.ativo == True).first()
        if not user:
            user = Usuario(
                id=gerar_uuid(),
                email="test_contatos@saas.com",
                nome="Atendente Teste Contatos",
                nivel="ADMIN",
                ativo=True,
                tenant_id=gerar_uuid()
            )
            db.add(user)
            db.commit()
            db.refresh(user)

        # Garantir cliente de teste
        cli = db.query(Cliente).filter(Cliente.tenant_id == user.tenant_id).first()
        if not cli:
            cli = Cliente(
                id=gerar_uuid(),
                cliente="Empresa Teste LTDA",
                cnpj="12345678000199",
                telefone="+5534988881111",
                responsavel="Carlos Silva",
                status="ATIVO",
                tenant_id=user.tenant_id
            )
            db.add(cli)
            db.commit()
            db.refresh(cli)

        yield {"user": user, "cliente": cli}
    finally:
        pass


def test_crud_contatos(client):
    # 1. Criar contato
    payload_create = {
        "nome": "João Silva",
        "telefone": "+5534977772222",
        "email": "joao@teste.com",
        "cargo_funcao": "Gerente Financeiro",
        "tipo": "CLIENTE_VINCULADO",
        "observacoes": "Contato principal do financeiro"
    }

    resp_create = client.post("/api/central/contatos", json=payload_create)
    assert resp_create.status_code == 200
    data_create = resp_create.json()
    assert data_create["status"] == "success"
    ct = data_create["contato"]
    assert ct["nome"] == "João Silva"
    assert ct["cargo_funcao"] == "Gerente Financeiro"

    ct_id = ct["id"]

    # 2. Listar contatos
    resp_list = client.get("/api/central/contatos")
    assert resp_list.status_code == 200
    data_list = resp_list.json()
    assert data_list["status"] == "success"
    assert len(data_list["contatos"]) >= 1

    # 3. Atualizar contato
    payload_update = {
        "nome": "João Silva Alterado",
        "telefone": "+5534977772222",
        "email": "joao.alterado@teste.com",
        "cargo_funcao": "Diretor Financeiro",
        "tipo": "CLIENTE_VINCULADO"
    }
    resp_update = client.put(f"/api/central/contatos/{ct_id}", json=payload_update)
    assert resp_update.status_code == 200
    assert resp_update.json()["status"] == "success"

    # 4. Deletar contato
    resp_del = client.delete(f"/api/central/contatos/{ct_id}")
    assert resp_del.status_code == 200
    assert resp_del.json()["status"] == "success"


def test_lookup_cliente_info_com_contatos(client):
    # 1. Criar fornecedor avulso (sem cliente_id)
    ct_payload = {
        "nome": "Maria Fornecedora",
        "telefone": "+5534966663333",
        "email": "maria@fornecedor.com",
        "cargo_funcao": "Vendedora",
        "tipo": "FORNECEDOR"
    }
    resp_ct = client.post("/api/central/contatos", json=ct_payload)
    assert resp_ct.status_code == 200
    ct_id = resp_ct.json()["contato"]["id"]

    # 2. Testar busca no cliente-info por telefone do fornecedor
    resp_lookup = client.get("/api/central/cliente-info?phone=%2B5534966663333")
    assert resp_lookup.status_code == 200
    data_lookup = resp_lookup.json()
    assert data_lookup["status"] == "success"
    assert data_lookup["contato"]["nome"] == "Maria Fornecedora"
    assert data_lookup["contato"]["tipo"] == "FORNECEDOR"

    # 3. Testar telefone não cadastrado
    resp_not_found = client.get("/api/central/cliente-info?phone=%2B5534900000000")
    assert resp_not_found.status_code == 200
    data_nf = resp_not_found.json()
    assert data_nf["status"] == "not_found"
    assert "clientes_disponiveis" in data_nf

    # Limpeza
    client.delete(f"/api/central/contatos/{ct_id}")


def test_listar_clientes_simplificados(client):
    """Valida que o endpoint /api/central/clientes-lista retorna empresas clientes formatadas."""
    resp = client.get("/api/central/clientes-lista")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    assert "clientes_disponiveis" in data
    assert len(data["clientes_disponiveis"]) > 0
    primeiro = data["clientes_disponiveis"][0]
    assert "id" in primeiro
    assert "nome" in primeiro
    assert "cnpj" in primeiro

