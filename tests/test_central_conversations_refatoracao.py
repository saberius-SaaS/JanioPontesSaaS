import asyncio
from unittest.mock import MagicMock, patch, AsyncMock
import pytest
from uuid import uuid4

from app.services.central_atendimento.conversation_service import (
    conversation_service,
    ConversationService,
    invalidar_cache_telefones_central,
    _CONVERSAS_CACHE
)


def test_conversations_resolver_info_por_telefone():
    """Valida a resolução rápida de telefone nos últimos 8 dígitos."""
    mapa = {
        "99112222": {
            "name": "Maria Gestora",
            "company": "Empresa XPTO",
            "display": "Maria Gestora (Empresa XPTO)"
        }
    }

    # 1. Telefone completo com DDI e DDD
    res = conversation_service.resolver_info_por_telefone("+553499112222", mapa)
    assert res is not None
    assert res["name"] == "Maria Gestora"
    assert res["company"] == "Empresa XPTO"
    assert res["display"] == "Maria Gestora (Empresa XPTO)"

    # 2. Resolução direta de display name
    disp = conversation_service.resolver_nome_por_telefone("+553499112222", mapa)
    assert disp == "Maria Gestora (Empresa XPTO)"

    # 3. Telefone não cadastrado
    res_none = conversation_service.resolver_info_por_telefone("+553490000000", mapa)
    assert res_none is None


def test_conversations_listar_conversas_sem_permissao():
    """Valida retorno vazio seguro quando o usuário não possui contas permitidas."""
    db_mock = MagicMock()
    user_mock = MagicMock()
    user_mock.id = uuid4()
    user_mock.nome = "Atendente Sem Acesso"
    user_mock.nivel = "OPERADOR"
    user_mock.tenant_id = uuid4()

    async def run_test():
        with patch("app.services.central_atendimento.conversations.fetcher._obter_contas_permitidas_usuario", return_value={}):
            res = await conversation_service.listar_conversas(db=db_mock, user=user_mock)
            assert res["status"] == "success"
            assert res["conversations"] == []
            assert res["counts_per_area"] == {"ALL": 0}

    asyncio.run(run_test())


def test_conversations_listar_conversas_com_sucesso():
    """Valida listagem de conversas com mock do Chatwoot e formatação completa."""
    db_mock = MagicMock()
    db_mock.query().filter().all.return_value = []
    user_mock = MagicMock()
    user_mock.id = uuid4()
    user_mock.nome = "Atendente Fiscal"
    user_mock.nivel = "OPERADOR"
    user_mock.tenant_id = uuid4()

    mock_chatwoot_resp = {
        "data": {
            "payload": [
                {
                    "id": 101,
                    "uuid": "conv-uuid-101",
                    "inbox_id": 1,
                    "status": "open",
                    "unread_count": 0,
                    "created_at": 1720000000,
                    "last_activity_at": 1720005000,
                    "meta": {
                        "sender": {
                            "id": 201,
                            "name": "Cliente João",
                            "phone_number": "+5534988881234"
                        }
                    },
                    "messages": []
                }
            ]
        }
    }

    _CONVERSAS_CACHE.clear()

    async def run_test():
        with patch("app.services.central_atendimento.conversations.fetcher._obter_contas_permitidas_usuario", return_value={"FISCAL": 2}), \
             patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req:
            mock_req.return_value = mock_chatwoot_resp

            res = await conversation_service.listar_conversas(db=db_mock, user=user_mock, area="ALL")
            assert res["status"] == "success"
            assert len(res["conversations"]) == 1
            conv = res["conversations"][0]
            assert conv["id"] == 101
            assert conv["client_phone"] == "+5534988881234"
            assert conv["area_key"] == "FISCAL"
            assert res["counts_per_area"]["FISCAL"] == 1
            assert res["counts_per_area"]["ALL"] == 1

    asyncio.run(run_test())


def test_conversations_atribuir_agente():
    """Valida delegação de atribuição de agente no Chatwoot."""
    async def run_test():
        with patch("app.core.chatwoot_service.chatwoot_service.assign_to_agent_id", new_callable=AsyncMock) as mock_assign:
            mock_assign.return_value = True
            sucesso = await conversation_service.atribuir_agente(account_id=2, conversation_id=101, agent_id=5)
            assert sucesso is True
            mock_assign.assert_called_once_with(101, 5, account_id=2)

    asyncio.run(run_test())


def test_conversations_alterar_status_resolved():
    """Valida encerramento de conversa com mock de Chatwoot e sincronização de ciclo de vida."""
    user_mock = MagicMock()
    user_mock.email = "operador@teste.com"
    user_mock.nome = "Operador Teste"

    async def run_test():
        with patch("app.core.chatwoot_service.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle, \
             patch("app.core.chatwoot_service.chatwoot_service.add_conversation_labels", new_callable=AsyncMock) as mock_labels, \
             patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
             patch("app.services.central_atendimento.lifecycle.lifecycle_service.sincronizar_encerramento_conta_principal", new_callable=AsyncMock) as mock_sync:
            mock_toggle.return_value = True
            mock_req.return_value = {"payload": {"meta": {"sender": {"phone_number": "+5534988881111"}}}}

            sucesso = await conversation_service.alterar_status(
                account_id=2,
                conversation_id=101,
                status="resolved",
                enviar_mensagem_encerramento=False,
                user=user_mock
            )
            assert sucesso is True
            mock_toggle.assert_called_once_with(101, status="resolved", account_id=2)

    asyncio.run(run_test())


def test_conversations_router_facade_backward_compatibility():
    """Valida que o roteador de conversas preserva 100% de compatibilidade retroativa com exports."""
    import app.routers.central_atendimento.conversations as conv_module

    assert hasattr(conv_module, "router")
    assert hasattr(conv_module, "listar_conversas")
    assert hasattr(conv_module, "listar_agentes_da_conta")
    assert hasattr(conv_module, "atribuir_agente_conversa")
    assert hasattr(conv_module, "alterar_status_conversa")
    assert hasattr(conv_module, "transferir_conversa")
    assert hasattr(conv_module, "limpar_conversas_expiradas_on_demand")
    assert hasattr(conv_module, "obter_diagnostico_conversa")
    assert hasattr(conv_module, "recuperar_sincronizacao_conversa")
    assert hasattr(conv_module, "obter_status_sincronizacao_conversa")
    assert hasattr(conv_module, "sincronizar_conversa_atendimento")
    assert hasattr(conv_module, "MENSAGEM_PADRAO_ENCERRAMENTO")
    assert hasattr(conv_module, "_CONVERSAS_CACHE")
    assert hasattr(conv_module, "_CACHE_TTL")
    assert hasattr(conv_module, "_LAST_KNOWN_ACCOUNT_CONVS")
    assert hasattr(conv_module, "invalidar_cache_telefones_central")
    assert hasattr(conv_module, "_obter_mapa_telefones_saas")
    assert hasattr(conv_module, "_resolver_info_por_telefone")
    assert hasattr(conv_module, "_resolver_nome_por_telefone")
    assert hasattr(conv_module, "_obter_usuario_atual")
    assert hasattr(conv_module, "_validar_permissao_conta")
    assert hasattr(conv_module, "_obter_contas_permitidas_usuario")
    assert hasattr(conv_module, "MAPA_NOMES_AREAS")
    assert hasattr(conv_module, "conversation_service")
    assert hasattr(conv_module, "chatwoot_service")
    assert hasattr(conv_module, "extract_phone_from_conversation")
    assert hasattr(conv_module, "extract_phone_from_contact_info")
