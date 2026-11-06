import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.database import get_db, engine
from app.models.usuario import Usuario
from app.models.cliente import Cliente
from app.models.contato import Contato
from app.models.base import Base, gerar_uuid
from unittest.mock import patch
from app.routers.central_atendimento.helpers import _obter_usuario_atual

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


def test_listar_clientes_simplificados(client, db):
    """Valida que o endpoint /api/central/clientes-lista retorna empresas clientes formatadas."""
    user = db.query(Usuario).filter(Usuario.ativo == True, Usuario.nivel.in_(["ADMIN", "MASTER"])).first() or db.query(Usuario).filter(Usuario.ativo == True).first()
    tenant_id = user.tenant_id if user else gerar_uuid()
    cli = Cliente(
        id=gerar_uuid(),
        cliente="Empresa Teste Central Ltda",
        nome_fantasia="Empresa Teste",
        cnpj="11222333000199",
        status="ATIVO",
        tenant_id=tenant_id
    )
    db.add(cli)
    db.commit()

    with patch("app.routers.central_atendimento.contacts._obter_usuario_atual", return_value=user):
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

    db.delete(cli)
    db.commit()


def test_resolucao_nome_cliente_whatsapp_na_listagem_conversas(client, db):
    """Valida que conversas marcadas como 'Cliente WhatsApp' no Chatwoot têm seu nome resolvido pelo SaaS."""
    from unittest.mock import patch, AsyncMock
    from app.routers.central_atendimento.conversations import invalidar_cache_telefones_central, _CONVERSAS_CACHE

    user = db.query(Usuario).filter(Usuario.ativo == True, Usuario.nivel.in_(["ADMIN", "MASTER"])).first() or db.query(Usuario).filter(Usuario.ativo == True).first()
    assert user is not None

    # 1. Cadastrar empresa e contato no SaaS
    cli = Cliente(
        id=gerar_uuid(),
        cliente="Supermercado Alfa LTDA",
        nome_fantasia="Supermercado Alfa",
        cnpj="11222333000144",
        telefone="+5534991110000",
        status="ATIVO",
        tenant_id=user.tenant_id
    )
    db.add(cli)
    db.commit()

    ct = Contato(
        id=gerar_uuid(),
        nome="Mariana Diretora",
        telefone="+5534991112222",
        tipo="CLIENTE_VINCULADO",
        cliente_id=cli.id,
        tenant_id=user.tenant_id
    )
    db.add(ct)
    db.commit()

    invalidar_cache_telefones_central()
    _CONVERSAS_CACHE.clear()

    # 2. Mockar retorno do Chatwoot com 'Cliente WhatsApp' para esse telefone
    mock_conversations = {
        "data": {
            "payload": [
                {
                    "id": 8844,
                    "account_id": 1,
                    "inbox_id": 1,
                    "status": "open",
                    "unread_count": 0,
                    "last_activity_at": 1729000000,
                    "meta": {
                        "sender": {
                            "id": 9991,
                            "name": "Cliente WhatsApp",
                            "phone_number": "+5534991112222"
                        }
                    },
                    "messages": []
                }
            ]
        }
    }

    async def mock_request(method, endpoint, *args, **kwargs):
        if "conversations" in endpoint:
            return mock_conversations
        return {}

    with patch("app.core.chatwoot_service.chatwoot_service._request", side_effect=mock_request), \
         patch("app.routers.central_atendimento.conversations._obter_usuario_atual", return_value=user):
        resp = client.get("/api/central/conversas?area=ALL&status_filter=open")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        convs = data["conversations"]
        target = next((c for c in convs if c["id"] == 8844), None)
        assert target is not None
        # O nome DEVE ser resolvido para o contato com a empresa entre parênteses
        assert target["client_name"] == "Mariana Diretora (Supermercado Alfa)"
        assert target["client_phone"] == "+5534991112222"

    # Limpeza
    db.delete(ct)
    db.delete(cli)
    db.commit()
    invalidar_cache_telefones_central()
    _CONVERSAS_CACHE.clear()


def test_atualizar_contato_em_todas_as_contas_chatwoot_service():
    """Valida o método de sincronização com o Chatwoot em background."""
    import asyncio
    from unittest.mock import patch, AsyncMock
    from app.core.chatwoot_service import chatwoot_service

    put_calls = []

    async def mock_request(method, endpoint, data=None, account_id=None, **kwargs):
        if method == "GET" and "contacts/search" in endpoint:
            return {
                "payload": [
                    {
                        "id": 555,
                        "name": "Cliente WhatsApp",
                        "phone_number": "+5534991112222"
                    }
                ]
            }
        elif method == "PUT" and "contacts/555" in endpoint:
            put_calls.append((endpoint, data, account_id))
            return {"payload": {"contact": {"id": 555, "name": data.get("name")}}}
        return {}

    with patch.object(chatwoot_service, "_request", side_effect=mock_request):
        atualizados = asyncio.run(
            chatwoot_service.atualizar_contato_em_todas_as_contas(
                phone_number="+5534991112222",
                new_name="Mariana Diretora (Supermercado Alfa)",
                email="mariana@alfa.com"
            )
        )
        assert atualizados > 0
        assert len(put_calls) > 0
        assert put_calls[0][1]["name"] == "Mariana Diretora (Supermercado Alfa)"
        assert put_calls[0][1]["email"] == "mariana@alfa.com"


