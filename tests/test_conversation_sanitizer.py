"""
Testes Automatizados do Serviço de Sanitização e Auto-Cura de Conversas (Sanitizer)
Regras P0: 100% Mocks, Zero Network Calls, Testes Síncronos (asyncio.run), < 0.50s por teste.
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.central_atendimento.sanitizer.rules import (
    is_admin_user,
    is_admin_email,
    parse_sanitizar_command
)
from app.services.central_atendimento.sanitizer.audit import (
    formatar_relatorio_sanitizacao,
    injetar_nota_auditoria
)
from app.services.central_atendimento.sanitizer.core import (
    ConversationSanitizer,
    conversation_sanitizer
)
from app.services.central_atendimento.command_service import command_service


# -------------------------------------------------------------------------
# 1. Testes de Regras, Permissões e Parsing
# -------------------------------------------------------------------------

def test_is_admin_user_validacoes():
    """Valida identificação de privilégios administrativos no SaaS."""
    admin_obj = MagicMock()
    admin_obj.tipo = "ADMIN"
    assert is_admin_user(admin_obj) is True

    admin_nivel_obj = MagicMock()
    admin_nivel_obj.nivel = "ADMIN"
    assert is_admin_user(admin_nivel_obj) is True

    master_nivel_obj = MagicMock()
    master_nivel_obj.nivel = "MASTER"
    assert is_admin_user(master_nivel_obj) is True

    superadmin_obj = MagicMock()
    superadmin_obj.tipo = "SUPERADMIN"
    assert is_admin_user(superadmin_obj) is True

    dict_admin = {"tipo": "admin", "is_admin": False}
    assert is_admin_user(dict_admin) is True

    dict_admin_nivel = {"nivel": "ADMIN"}
    assert is_admin_user(dict_admin_nivel) is True

    user_comum = MagicMock()
    user_comum.tipo = "ATENDENTE"
    user_comum.nivel = "USER"
    user_comum.is_admin = False
    assert is_admin_user(user_comum) is False

    assert is_admin_user(None) is False


def test_is_admin_email_validacoes():
    """Valida identificação de e-mails autorizados para comandos administrativos."""
    assert is_admin_email("janiopontes@janiopontes.com.br") is True
    assert is_admin_email("contato@janiopontes.com.br") is True
    assert is_admin_email("colaborador@janiopontes.com.br") is True
    assert is_admin_email("cliente@externo.com.br") is False
    assert is_admin_email(None) is False
    assert is_admin_email("") is False


def test_parse_sanitizar_command():
    """Valida parsing sintático dos comandos de sanitização no chat."""
    cmd1 = parse_sanitizar_command("!sanitizar")
    assert cmd1 is not None
    assert cmd1["command"] == "!sanitizar"
    assert cmd1["is_force"] is False

    cmd2 = parse_sanitizar_command("!sanitizar force")
    assert cmd2 is not None
    assert cmd2["is_force"] is True

    cmd3 = parse_sanitizar_command("/sanitizar")
    assert cmd3 is not None
    assert cmd3["command"] == "/sanitizar"

    cmd4 = parse_sanitizar_command("!sanitize")
    assert cmd4 is not None
    assert cmd4["command"] == "!sanitize"

    cmd5 = parse_sanitizar_command("#sanitizar")
    assert cmd5 is not None
    assert cmd5["command"] == "#sanitizar"

    assert parse_sanitizar_command("bom dia atendente") is None
    assert parse_sanitizar_command("#fiscal") is None
    assert parse_sanitizar_command(None) is None


# -------------------------------------------------------------------------
# 2. Testes de Auditoria e Formatação de Notas Internas
# -------------------------------------------------------------------------

def test_formatar_relatorio_sanitizacao():
    """Verifica formatação do relatório interno de sanitização."""
    detalhes = {
        "phone": "+5534999998888",
        "bot_travado": True,
        "ia_resetada": True,
        "atendente": "Alriane (Fiscal)",
        "conversation_id": 1234
    }
    texto = formatar_relatorio_sanitizacao("Janio Pontes", detalhes)
    assert "Sanitização Concluída pelo Administrador Janio Pontes" in texto
    assert "Normalizado para Aberto" in texto
    assert "+5534999998888" in texto
    assert "Alriane (Fiscal)" in texto
    assert "Resetada" in texto


def test_injetar_nota_auditoria_mocked():
    """Verifica injeção da nota privada com mock de chatwoot_service._request."""
    async def _run():
        with patch("app.services.central_atendimento.sanitizer.audit.chatwoot_service._request", new_callable=AsyncMock) as mock_req:
            mock_req.return_value = {"id": 999}
            res = await injetar_nota_auditoria(
                account_id=2,
                conversation_id=123,
                admin_nome="Admin Teste",
                detalhes={"phone": "34999998888", "bot_travado": True, "ia_resetada": True}
            )
            assert res is True
            mock_req.assert_called_once()
            call_kwargs = mock_req.call_args[1]
            assert call_kwargs["endpoint"] == "conversations/123/messages"
            assert call_kwargs["data"]["private"] is True
            assert call_kwargs["data"]["message_type"] == "outgoing"

    asyncio.run(_run())


# -------------------------------------------------------------------------
# 3. Testes do Orquestrador Central (ConversationSanitizer)
# -------------------------------------------------------------------------

def test_conversation_sanitizer_fluxo_completo():
    """Valida a esteira completa de sanitização de conversas com todos os passos mockados."""
    async def _run():
        sanitizer = ConversationSanitizer()

        fake_conv = {
            "id": 555,
            "status": "pending",
            "meta": {
                "sender": {
                    "id": 88,
                    "phone_number": "+5534991112222",
                    "name": "Cliente Teste"
                },
                "assignee": {
                    "id": 10,
                    "name": "Operador Suporte"
                }
            }
        }

        # Mock das dependências externas
        with patch("app.services.central_atendimento.sanitizer.core.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
             patch("app.services.central_atendimento.sanitizer.core.chatwoot_service.limpar_ativo_departamento") as mock_limpar_cache, \
             patch("app.services.central_atendimento.sanitizer.core.chatwoot_service.add_conversation_labels", new_callable=AsyncMock) as mock_add_labels, \
             patch("app.services.central_atendimento.sanitizer.core.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle_status, \
             patch("app.services.central_atendimento.sanitizer.core.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock) as mock_travar_bot, \
             patch("app.services.central_atendimento.sanitizer.core.injetar_nota_auditoria", new_callable=AsyncMock) as mock_injetar_audit, \
             patch("app.services.central_atendimento.sanitizer.core.curar_e_sincronizar_janela", new_callable=AsyncMock) as mock_healing, \
             patch("app.services.central_atendimento.sanitizer.core.ai_triage_service") as mock_triage:

            mock_healing.return_value = {"sincronizadas": 0, "janela_reativada": False}

            mock_req.return_value = fake_conv
            mock_travar_bot.return_value = True
            mock_injetar_audit.return_value = True
            mock_triage._session_states = {"5534991112222": {"state": "awaiting_company"}}

            resultado = await sanitizer.sanitizar(
                account_id=2,
                conversation_id=555,
                admin_nome="Admin Janio"
            )

            assert resultado["status"] == "success"
            assert resultado["phone"] == "+5534991112222"
            assert resultado["bot_travado"] is True
            assert resultado["ia_resetada"] is True
            assert resultado["atendente"] == "Operador Suporte"

            # Confirma que o estado da IA foi removido
            assert "5534991112222" not in mock_triage._session_states

            # Confirma que os métodos de retaguarda foram chamados
            mock_limpar_cache.assert_called()
            mock_travar_bot.assert_called_once_with("+5534991112222")
            mock_add_labels.assert_called_once_with(
                conversation_id=555,
                labels=["sistema", "proativo"],
                account_id=2
            )
            mock_toggle_status.assert_called_once_with(
                conversation_id=555,
                status="open",
                account_id=2
            )
            mock_injetar_audit.assert_called_once()

    asyncio.run(_run())


# -------------------------------------------------------------------------
# 4. Testes de Integração com o CommandService (In-Chat !sanitizar)
# -------------------------------------------------------------------------

def test_command_service_sanitizar_acionamento_admin():
    """Valida se o CommandService detecta e executa !sanitizar quando acionado por admin."""
    async def _run():
        payload = {
            "message_type": "outgoing",
            "content": "!sanitizar",
            "sender": {
                "type": "user",
                "email": "janiopontes@janiopontes.com.br",
                "name": "Janio Pontes"
            },
            "conversation": {
                "id": 777,
                "account_id": 3
            }
        }

        with patch("app.services.central_atendimento.sanitizer.core.conversation_sanitizer.sanitizar", new_callable=AsyncMock) as mock_sanitizar:
            mock_sanitizar.return_value = {"status": "success"}

            executou = await command_service.verificar_e_executar_atalho_chat(payload)
            assert executou is True
            mock_sanitizar.assert_called_once_with(
                account_id=3,
                conversation_id=777,
                admin_nome="Janio Pontes"
            )

    asyncio.run(_run())


def test_command_service_sanitizar_bloqueio_nao_admin():
    """Valida que remetente comum não pode acionar !sanitizar."""
    async def _run():
        payload = {
            "message_type": "outgoing",
            "content": "!sanitizar",
            "sender": {
                "type": "user",
                "email": "atendente_estagiario@externo.com",
                "name": "Estagiário"
            },
            "conversation": {
                "id": 888,
                "account_id": 4
            }
        }

        with patch("app.services.central_atendimento.sanitizer.core.conversation_sanitizer.sanitizar", new_callable=AsyncMock) as mock_sanitizar:
            executou = await command_service.verificar_e_executar_atalho_chat(payload)
            assert executou is False
            mock_sanitizar.assert_not_called()

    asyncio.run(_run())


def test_parse_sanitizar_command_com_telefone_e_area():
    """Valida extração de número de telefone e setor no comando !sanitizar."""
    cmd1 = parse_sanitizar_command("!sanitizar 34999998888")
    assert cmd1 is not None
    assert cmd1["target_phone"] == "34999998888"
    assert cmd1["target_area"] is None

    cmd2 = parse_sanitizar_command("!sanitizar (34) 99888-7777 #fiscal")
    assert cmd2 is not None
    assert cmd2["target_phone"] == "34998887777"
    assert cmd2["target_area"] == "FISCAL"


def test_conversation_sanitizer_por_telefone_fluxo():
    """Valida o método sanitizar_por_telefone com todos os passos mockados."""
    async def _run():
        sanitizer = ConversationSanitizer()

        fake_search_res = [{"id": 101, "name": "Contato Teste"}]
        fake_conv_res = [{"id": 505, "status": "pending"}]

        with patch("app.services.central_atendimento.sanitizer.core.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
             patch("app.services.central_atendimento.sanitizer.core.chatwoot_service.limpar_ativo_departamento") as mock_limpar_cache, \
             patch("app.services.central_atendimento.sanitizer.core.chatwoot_service.add_conversation_labels", new_callable=AsyncMock) as mock_add_labels, \
             patch("app.services.central_atendimento.sanitizer.core.chatwoot_service.toggle_conversation_status", new_callable=AsyncMock) as mock_toggle_status, \
             patch("app.services.central_atendimento.sanitizer.core.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock) as mock_travar_bot, \
             patch("app.services.central_atendimento.sanitizer.core.injetar_nota_auditoria", new_callable=AsyncMock) as mock_injetar_audit, \
             patch("app.services.central_atendimento.sanitizer.core.curar_e_sincronizar_janela", new_callable=AsyncMock) as mock_healing, \
             patch("app.services.central_atendimento.sanitizer.core.ai_triage_service") as mock_triage:

            mock_healing.return_value = {"sincronizadas": 0, "janela_reativada": False}

            # Retorno condicional do _request
            def _fake_request(*args, **kwargs):
                endpoint = kwargs.get("endpoint") or (args[1] if len(args) > 1 else "")
                if "contacts/search" in endpoint:
                    return fake_search_res
                if "/conversations" in endpoint:
                    return fake_conv_res
                return {}

            mock_req.side_effect = _fake_request
            mock_travar_bot.return_value = True
            mock_injetar_audit.return_value = True
            mock_triage._session_states = {"5534998887777": {"state": "waiting"}}

            resultado = await sanitizer.sanitizar_por_telefone(
                phone_number="34998887777",
                admin_nome="Janio Admin",
                target_area="FISCAL"
            )

            assert resultado["status"] == "success"
            assert resultado["bot_travado"] is True
            assert resultado["ia_resetada"] is True
            assert "5534998887777" not in mock_triage._session_states
            assert len(resultado["conversas_afetadas"]) > 0

    asyncio.run(_run())


def test_command_service_sanitizar_por_telefone_acionamento():
    """Valida que !sanitizar com telefone chama sanitizar_por_telefone."""
    async def _run():
        payload = {
            "message_type": "outgoing",
            "content": "!sanitizar 34991113333 #pessoal",
            "sender": {
                "type": "user",
                "email": "janiopontes@janiopontes.com.br",
                "name": "Janio Pontes"
            },
            "conversation": {
                "id": 999,
                "account_id": 1
            }
        }

        with patch("app.services.central_atendimento.sanitizer.core.conversation_sanitizer.sanitizar_por_telefone", new_callable=AsyncMock) as mock_sanitizar_tel:
            mock_sanitizar_tel.return_value = {"status": "success", "conversas_afetadas": []}

            executou = await command_service.verificar_e_executar_atalho_chat(payload)
            assert executou is True
            mock_sanitizar_tel.assert_called_once_with(
                phone_number="34991113333",
                admin_nome="Janio Pontes",
                target_area="PESSOAL"
            )

    asyncio.run(_run())


# -------------------------------------------------------------------------
# 5. Testes do Módulo de Auto-Cura e Sincronização (Healing)
# -------------------------------------------------------------------------

def test_curar_e_sincronizar_janela_com_mensagens_retidas():
    """Valida injeção de mensagens retidas na Conta 1 para o setor via Meta Webhook."""
    from app.services.central_atendimento.sanitizer.healing import curar_e_sincronizar_janela

    async def _run():
        with patch("app.services.central_atendimento.sanitizer.healing.chatwoot_service.get_conversation_messages", new_callable=AsyncMock) as mock_msgs, \
             patch("app.services.central_atendimento.sanitizer.healing.chatwoot_service.find_conversation_by_phone", new_callable=AsyncMock) as mock_find, \
             patch("app.services.central_atendimento.sanitizer.healing.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
             patch("app.services.central_atendimento.sanitizer.healing.chatwoot_service.registrar_ativo_departamento") as mock_reg:

            # Conta setorial (Conta 3) não tem a mensagem "ok"
            mock_msgs.side_effect = [
                # Mensagens do setor
                [{"id": 1, "message_type": 1, "content": "Olá cliente", "created_at": 1000}],
                # Mensagens da Conta 1 (possui resposta do cliente "ok")
                [
                    {"id": 2, "message_type": 0, "content": "ok", "created_at": 2000, "private": False}
                ]
            ]
            mock_find.return_value = 111
            mock_inject.return_value = True

            res = await curar_e_sincronizar_janela(
                account_id=3,
                conversation_id=328,
                phone_number="+5534991462647",
                client_name="Dr Ricardo"
            )

            assert res["sincronizadas"] == 1
            assert res["janela_reativada"] is True
            mock_inject.assert_called_once()
            mock_reg.assert_called()

    asyncio.run(_run())


def test_curar_e_sincronizar_janela_reativacao_sintetica_quando_fechada():
    """Valida re-engajamento sintético quando setor não possui mensagens pendentes mas janela está fechada."""
    from app.services.central_atendimento.sanitizer.healing import curar_e_sincronizar_janela

    async def _run():
        with patch("app.services.central_atendimento.sanitizer.healing.chatwoot_service.get_conversation_messages", new_callable=AsyncMock) as mock_msgs, \
             patch("app.services.central_atendimento.sanitizer.healing.chatwoot_service.find_conversation_by_phone", new_callable=AsyncMock) as mock_find, \
             patch("app.services.central_atendimento.sanitizer.healing.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inject, \
             patch("app.services.central_atendimento.sanitizer.healing.chatwoot_service.registrar_ativo_departamento") as mock_reg:

            # Setor com apenas mensagens do atendente (sem cliente -> can_reply False)
            mock_msgs.side_effect = [
                [{"id": 10, "message_type": 1, "content": "Template enviado", "created_at": 1000}],
                []  # Conta 1 sem novas
            ]
            mock_find.return_value = None
            mock_inject.return_value = True

            res = await curar_e_sincronizar_janela(
                account_id=3,
                conversation_id=328,
                phone_number="+5534991462647"
            )

            assert res["sincronizadas"] == 0
            assert res["janela_reativada"] is True
            mock_inject.assert_called_once()
            call_kwargs = mock_inject.call_args[1]
            assert "Atendimento sincronizado" in call_kwargs["content"]
            mock_reg.assert_called()

    asyncio.run(_run())

