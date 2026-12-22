import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from fastapi import HTTPException


def test_facade_reexport():
    """Valida que o Facade reexporta todas as classes, instâncias e helpers originais."""
    from app.services.central_atendimento.diagnostic_service import (
        ConversationDiagnosticService,
        diagnostic_service,
        _format_timestamp_br,
        _obter_area_e_inbox_por_account,
    )

    assert isinstance(diagnostic_service, ConversationDiagnosticService)
    assert hasattr(diagnostic_service, "diagnosticar_conversa")
    assert hasattr(diagnostic_service, "recuperar_conversa")
    assert hasattr(diagnostic_service, "verificar_status_sincronizacao")
    assert hasattr(diagnostic_service, "sincronizar_mensagens_retidas")
    assert hasattr(diagnostic_service, "_obter_area_e_inbox_por_account")
    assert callable(_format_timestamp_br)
    assert callable(_obter_area_e_inbox_por_account)


def test_format_timestamp_br():
    """Valida conversão de timestamp para formatação em horário de Brasília (UTC-3)."""
    from app.services.central_atendimento.diagnostic._common import _format_timestamp_br

    assert _format_timestamp_br(None) == ""
    assert _format_timestamp_br("") == ""

    # 1700000000 = 2023-11-14 22:13:20 UTC -> 19:13 BRT
    formatted = _format_timestamp_br(1700000000)
    assert "14/11/2023" in formatted
    assert "19:13" in formatted


def test_obter_area_e_inbox_por_account():
    """Valida mapeamento de conta setorial para chave de área e número de inbox."""
    from app.services.central_atendimento.diagnostic._common import _obter_area_e_inbox_por_account

    area_key, area_nome, inbox_phone = _obter_area_e_inbox_por_account(999999)
    assert area_key == "DIRETORIA"
    assert len(inbox_phone) >= 10


def test_diagnosticar_conversa_restricao_acesso():
    """Valida que usuários sem nível ADMIN ou MASTER recebem HTTP 403."""
    from app.services.central_atendimento.diagnostic_service import diagnostic_service

    mock_user = MagicMock()
    mock_user.nivel = "ATENDENTE"

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(diagnostic_service.diagnosticar_conversa(1, 100, mock_user))

    assert exc_info.value.status_code == 403


def test_diagnosticar_conversa_sucesso_sincronizado():
    """Valida diagnóstico completo de conversa perfeitamente sincronizada."""
    from app.services.central_atendimento.diagnostic_service import diagnostic_service

    mock_user = MagicMock()
    mock_user.nivel = "ADMIN"

    sector_conv_payload = {
        "id": 100,
        "account_id": 2,
        "status": "open",
        "created_at": 1700000000,
        "meta": {"sender": {"name": "Cliente Teste", "phone_number": "+5534999999999"}}
    }

    sector_msgs = [
        {
            "id": 1,
            "message_type": 0,
            "private": False,
            "content": "Olá, preciso de suporte",
            "created_at": 1700000010
        }
    ]

    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock) as mock_msgs, \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", new_callable=AsyncMock) as mock_find, \
         patch("app.core.chatwoot_service.chatwoot_service.obter_ativo_departamento", return_value=None), \
         patch("app.services.central_atendimento.diagnostic.inspector._calcular_can_reply_conversa", return_value=True):

        mock_req.return_value = sector_conv_payload
        mock_msgs.return_value = sector_msgs
        mock_find.return_value = None

        result = asyncio.run(diagnostic_service.diagnosticar_conversa(2, 100, mock_user))

        assert result["status"] == "success"
        assert result["conversation_id"] == 100
        assert result["diagnostico"]["state"] == "ok"
        assert result["diagnostico"]["can_recover"] is False


def test_verificar_status_sincronizacao_detecta_mensagens_retidas():
    """Valida detecção de mensagens retidas na Conta 1 ausentes na conta setorial."""
    import time
    from app.services.central_atendimento.diagnostic_service import diagnostic_service

    agora = int(time.time())
    sector_conv = {
        "id": 200,
        "created_at": agora - 120,
        "meta": {"sender": {"name": "Cliente VIP", "phone_number": "+5534888888888"}}
    }
    sector_msgs = [
        {"id": 10, "message_type": 0, "private": False, "content": "Primeira mensagem", "created_at": agora - 110}
    ]
    main_msgs = [
        {"id": 10, "message_type": 0, "private": False, "content": "Primeira mensagem", "created_at": agora - 110},
        {"id": 11, "message_type": 0, "private": False, "content": "Mensagem urgente pendente", "created_at": agora - 60}
    ]

    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch("app.core.chatwoot_service.chatwoot_service.get_conversation_messages", new_callable=AsyncMock) as mock_msgs, \
         patch("app.core.chatwoot_service.chatwoot_service.find_conversation_by_phone", new_callable=AsyncMock) as mock_find:

        mock_req.return_value = sector_conv
        mock_msgs.side_effect = [sector_msgs, main_msgs]
        mock_find.return_value = 999

        status = asyncio.run(diagnostic_service.verificar_status_sincronizacao(2, 200))

        assert status["desincronizado"] is True
        assert status["missing_count"] == 1
        assert "Mensagem urgente pendente" in status["missing_messages"][0]["content"]


def test_recuperar_conversa_injecao_e_sucesso():
    """Valida execução da ação corretiva injetando mensagens e reativando janela 24h."""
    from app.services.central_atendimento.diagnostic_service import diagnostic_service

    mock_user = MagicMock()
    mock_user.nivel = "MASTER"
    mock_user.nome = "Diretor"
    mock_user.email = "diretor@empresa.com"

    mock_diag_ret = {
        "client_phone": "+5534999991111",
        "client_name": "Cliente Teste",
        "inbox_phone": "+553433186219",
        "diagnostico": {
            "missing_messages": [
                {
                    "content": "Preciso de retorno",
                    "created_at": 1700000100,
                    "created_at_fmt": "14/11/2023 às 19:15"
                }
            ]
        }
    }

    with patch.object(diagnostic_service, "diagnosticar_conversa", new_callable=AsyncMock) as mock_diag, \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inj, \
         patch("app.core.chatwoot_service.chatwoot_service.get_agent_by_email", new_callable=AsyncMock, return_value=5), \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.garantir_conversa_aberta", new_callable=AsyncMock) as mock_open, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock) as mock_bot, \
         patch("app.core.chatwoot_service.chatwoot_service.registrar_ativo_departamento") as mock_cache, \
         patch("app.core.chatwoot_service.chatwoot_service.send_message_with_attachments", new_callable=AsyncMock) as mock_note:

        mock_diag.return_value = mock_diag_ret

        res = asyncio.run(diagnostic_service.recuperar_conversa(2, 300, mock_user))

        assert res["status"] == "success"
        assert res["injected_count"] == 1
        assert mock_inj.call_count == 1
        assert mock_open.call_count == 1
        assert mock_bot.call_count == 1
        assert mock_cache.call_count == 1
        assert mock_note.call_count == 1


def test_sincronizar_mensagens_retidas_operador():
    """Valida sincronização direta de mensagens pendentes pelo operador no chat."""
    from app.services.central_atendimento.diagnostic_service import diagnostic_service

    mock_user = MagicMock()
    mock_user.nome = "Operador"
    mock_user.email = "operador@empresa.com"

    sector_conv = {
        "id": 400,
        "created_at": 1700000000,
        "meta": {"sender": {"name": "Cliente Direto", "phone_number": "+5534999992222"}}
    }

    status_sync = {
        "missing_messages": [
            {
                "content": "Comprovante anexado",
                "created_at": 1700000200,
                "created_at_fmt": "14/11/2023 às 19:16"
            }
        ]
    }

    with patch("app.core.chatwoot_service.chatwoot_service._request", new_callable=AsyncMock) as mock_req, \
         patch.object(diagnostic_service, "verificar_status_sincronizacao", new_callable=AsyncMock, return_value=status_sync), \
         patch("app.core.chatwoot_service.chatwoot_service.inject_incoming_whatsapp_message", new_callable=AsyncMock) as mock_inj, \
         patch("app.core.chatwoot_service.chatwoot_service.get_agent_by_email", new_callable=AsyncMock, return_value=7), \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.garantir_conversa_aberta", new_callable=AsyncMock), \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock), \
         patch("app.core.chatwoot_service.chatwoot_service.registrar_ativo_departamento"):

        mock_req.return_value = sector_conv

        res = asyncio.run(diagnostic_service.sincronizar_mensagens_retidas(2, 400, mock_user))

        assert res["status"] == "success"
        assert res["injected_count"] == 1
        assert mock_inj.call_count == 1
