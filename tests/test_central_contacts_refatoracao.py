import asyncio
from unittest.mock import MagicMock, patch, AsyncMock
import pytest
from uuid import uuid4

from app.services.central_atendimento.contact_service import contact_service, ContactService
from app.models.contato import Contato
from app.models.cliente import Cliente


def test_contact_service_gerar_nome_chatwoot():
    """Valida a padronização de nome de exibição no Chatwoot com ou sem empresa vinculada."""
    db_mock = MagicMock()
    
    # 1. Sem cliente_id vinculado
    nome_simples = contact_service.gerar_nome_chatwoot("Carlos Alberto", None, db_mock)
    assert nome_simples == "Carlos Alberto"

    # 2. Com cliente_id e nome fantasia
    c_id = uuid4()
    cli_mock = MagicMock()
    cli_mock.nome_fantasia = "Alfa Transportes"
    cli_mock.cliente = "Alfa Logistica LTDA"
    db_mock.query().filter().first.return_value = cli_mock

    nome_com_fantasia = contact_service.gerar_nome_chatwoot("Carlos Alberto", c_id, db_mock)
    assert nome_com_fantasia == "Carlos Alberto (Alfa Transportes)"

    # 3. Com cliente_id e apenas razão social
    cli_mock.nome_fantasia = None
    nome_com_razao = contact_service.gerar_nome_chatwoot("Carlos Alberto", c_id, db_mock)
    assert nome_com_razao == "Carlos Alberto (Alfa Logistica LTDA)"


def test_contact_service_formatar_contato_dict():
    """Valida a serialização padronizada do modelo Contato."""
    ct = Contato(
        id=uuid4(),
        nome="Mariana Souza",
        telefone="+5534988887777",
        email="mariana@empresa.com",
        cargo_funcao="Gerente Financeiro",
        tipo="CLIENTE_VINCULADO",
        observacoes="Contato principal"
    )

    d = contact_service.formatar_contato_dict(ct, cliente_nome="Empresa Teste")
    assert d["id"] == str(ct.id)
    assert d["nome"] == "Mariana Souza"
    assert d["telefone"] == "+5534988887777"
    assert d["cliente_nome"] == "Empresa Teste"
    assert d["tipo"] == "CLIENTE_VINCULADO"


def test_contact_service_obter_clientes_simplificados():
    """Valida a listagem simplificada de clientes com deduplicação de nomes e filtros."""
    db_mock = MagicMock()
    cli1 = MagicMock()
    cli1.id = uuid4()
    cli1.cliente = "Beta Comercio LTDA"
    cli1.nome_fantasia = "Beta Modas"
    cli1.cnpj = "12345678000100"

    cli2 = MagicMock()
    cli2.id = uuid4()
    cli2.cliente = "Gama Servicos"
    cli2.nome_fantasia = "Gama Servicos"
    cli2.cnpj = "98765432000199"

    db_mock.query().filter().order_by().all.return_value = [cli1, cli2]

    res = contact_service.obter_clientes_simplificados(db_mock)
    assert len(res) == 2
    assert res[0]["nome"] == "Beta Comercio LTDA (Beta Modas)"
    assert res[1]["nome"] == "Gama Servicos"


def test_contact_service_obter_raio_x_cliente_not_found():
    """Valida resposta estruturada de raio-x quando telefone não é localizado."""
    db_mock = MagicMock()
    db_mock.query().filter().order_by().all.return_value = []
    db_mock.query(Contato).all.return_value = []
    db_mock.query(Cliente).all.return_value = []

    res = contact_service.obter_raio_x_cliente(db_mock, phone="+5534900000000")
    assert res["status"] == "not_found"
    assert "clientes_disponiveis" in res
    assert res["phone"] == "+5534900000000"


def test_contact_service_consultar_status_janela():
    """Valida checagem assíncrona da janela Meta 24h com mock de conversas do Chatwoot."""
    db_mock = MagicMock()
    
    mock_conv = {
        "id": 1234,
        "status": "open",
        "activity_time": 1720000000,
        "is_open": True,
        "is_recent": True,
        "can_reply": True
    }

    async def run_test():
        with patch("app.core.chatwoot_service.chatwoot_service.find_latest_conversation_by_phone", new_callable=AsyncMock) as mock_find:
            mock_find.return_value = mock_conv
            with patch("time.time", return_value=1720010000): # ~2.7 horas depois (dentro da janela de 24h)
                res = await contact_service.consultar_status_janela(
                    db=db_mock,
                    telefone="+5534991112222"
                )
                assert res["status"] == "success"
                assert res["janela_aberta"] is True
                assert res["horas_restantes"] > 20
                assert res["ultima_conversa"]["id"] == 1234

    asyncio.run(run_test())


def test_contact_service_importar_contatos_chatwoot():
    """Valida sincronização em lote de contatos do Chatwoot para o PostgreSQL sem chamadas de rede reais."""
    db_mock = MagicMock()
    db_mock.query().all.return_value = []
    
    cw_contacts = [
        {
            "id": 991,
            "name": "Cliente Novo Chatwoot",
            "phone_number": "+5534998881234",
            "email": "contato@novo.com"
        }
    ]

    mock_user = MagicMock()
    mock_user.tenant_id = uuid4()

    async def run_test():
        with patch("app.core.chatwoot_service.chatwoot_service.list_all_contacts", new_callable=AsyncMock) as mock_list, \
             patch("app.services.central_atendimento.contact_service._obter_contas_permitidas_usuario", return_value={"FINANCEIRO": 1}):
            mock_list.return_value = cw_contacts
            
            res = await contact_service.importar_contatos_chatwoot(db=db_mock, user=mock_user)
            assert res["status"] == "success"
            assert res["criados"] == 1
            assert db_mock.add.called
            assert db_mock.commit.called

    asyncio.run(run_test())


def test_contacts_router_facade_backward_compatibility():
    """Valida que o roteador de contatos preserva 100% de compatibilidade retroativa com exports."""
    import app.routers.central_atendimento.contacts as c_module
    
    assert hasattr(c_module, "router")
    assert hasattr(c_module, "listar_contatos")
    assert hasattr(c_module, "criar_contato")
    assert hasattr(c_module, "atualizar_contato")
    assert hasattr(c_module, "deletar_contato")
    assert hasattr(c_module, "listar_clientes_simplificados")
    assert hasattr(c_module, "obter_raio_x_cliente")
    assert hasattr(c_module, "importar_contatos_chatwoot")
    assert hasattr(c_module, "iniciar_conversa_outbound")
    assert hasattr(c_module, "executar_disparo_multiplo")
    assert hasattr(c_module, "consultar_status_janela")
    assert hasattr(c_module, "_obter_usuario_atual")
    assert hasattr(c_module, "_obter_contas_permitidas_usuario")
    assert hasattr(c_module, "invalidar_cache_telefones_central")
    assert hasattr(c_module, "_CONVERSAS_CACHE")
    assert hasattr(c_module, "contact_service")
