"""Tests for cliente_service and cliente router refactoring (Item 3.4).

Follows project rules:
- def test_...() synchronous only (asyncio.run for async calls)
- Zero network calls / mocked email service
- Execution time < 500ms
"""
import asyncio
import datetime
import json
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app import models
from app.services.cliente_service import (
    sanitizar_cnpj,
    sanitizar_responsavel,
    validar_e_sanitizar_emails,
    filtro_formatar_cnpj,
    gerar_chave_aleatoria,
    _coletar_emails_cliente,
    gerar_e_enviar_chaves_portal,
    montar_panorama_cliente,
)


def test_sanitizar_cnpj():
    assert sanitizar_cnpj(None) is None
    assert sanitizar_cnpj("") == ""
    assert sanitizar_cnpj("   ") is None
    assert sanitizar_cnpj("12.345.678/0001-90") == "12345678000190"
    assert sanitizar_cnpj("12345678000190") == "12345678000190"


def test_sanitizar_responsavel():
    assert sanitizar_responsavel(None) is None
    assert sanitizar_responsavel("") is None
    assert sanitizar_responsavel("  -  ") is None
    assert sanitizar_responsavel(" - Maria Silva - ") == "Maria Silva"
    assert sanitizar_responsavel("João Santos") == "João Santos"


def test_validar_e_sanitizar_emails():
    assert validar_e_sanitizar_emails(None) is None
    assert validar_e_sanitizar_emails("") is None
    
    valido = "User1@Test.com; user2@test.com.br\nUSER3@DOMINIO.ORG"
    resultado = validar_e_sanitizar_emails(valido)
    assert resultado == "user1@test.com, user2@test.com.br, user3@dominio.org"

    with pytest.raises(ValueError, match="E-mail inválido"):
        validar_e_sanitizar_emails("valido@test.com, email-invalido-sem-arroba")


def test_filtro_formatar_cnpj():
    assert filtro_formatar_cnpj(None) == "-"
    assert filtro_formatar_cnpj("") == "-"
    assert filtro_formatar_cnpj("12345678000190") == "12.345.678/0001-90"
    assert filtro_formatar_cnpj("12.345.678/0001-90") == "12.345.678/0001-90"
    assert filtro_formatar_cnpj("123") == "123"


def test_gerar_chave_aleatoria():
    chave = gerar_chave_aleatoria()
    assert chave.startswith("JP-")
    assert len(chave) == 9
    corpo = chave[3:]
    for char in ['O', '0', 'I', '1']:
        assert char not in corpo


def test_coletar_emails_cliente():
    cliente = MagicMock(spec=models.Cliente)
    cliente.id = uuid4()
    cliente.email = "fiscal@empresa.com; contato@empresa.com"
    cliente.email_fiscal = None
    cliente.email_contabil = "contabil@empresa.com"
    cliente.email_pessoal = None
    cliente.email_societario = None
    cliente.email_acesso_sensivel = None
    cliente.regras_roteamento = json.dumps({
        "diretoria": "diretoria@empresa.com"
    })

    emails = _coletar_emails_cliente(cliente)
    assert "fiscal@empresa.com" in emails
    assert "contato@empresa.com" in emails
    assert "contabil@empresa.com" in emails
    assert "diretoria@empresa.com" in emails
    assert len(emails) == 4


def test_gerar_e_enviar_chaves_portal_sem_emails():
    cliente = MagicMock(spec=models.Cliente)
    cliente.id = uuid4()
    cliente.email = None
    cliente.email_fiscal = None
    cliente.email_contabil = None
    cliente.email_pessoal = None
    cliente.email_societario = None
    cliente.email_acesso_sensivel = None
    cliente.regras_roteamento = None

    db = MagicMock()
    res = asyncio.run(gerar_e_enviar_chaves_portal(db, cliente, forcar_todos=False))
    assert res["ok"] is False
    assert "Nenhum e-mail" in res["error"]


def test_gerar_e_enviar_chaves_portal_sucesso():
    cliente = MagicMock(spec=models.Cliente)
    cliente.id = uuid4()
    cliente.cliente = "Empresa Teste Ltda"
    cliente.email = "contato@empresa.com"
    cliente.email_fiscal = None
    cliente.email_contabil = None
    cliente.email_pessoal = None
    cliente.email_societario = None
    cliente.email_acesso_sensivel = None
    cliente.regras_roteamento = None
    cliente.chaves_acesso = None

    db = MagicMock()

    with patch("app.core.email_service.email_service.enviar_email", new_callable=AsyncMock) as mock_send:
        mock_send.return_value = True
        res = asyncio.run(gerar_e_enviar_chaves_portal(db, cliente, forcar_todos=False))
        assert res["ok"] is True
        assert "contato@empresa.com" in res["destinatarios"]
        assert db.commit.called
        assert cliente.chaves_acesso is not None
        chaves = json.loads(cliente.chaves_acesso)
        assert "contato@empresa.com" in chaves
        assert "hash" in chaves["contato@empresa.com"]


def test_montar_panorama_cliente():
    cliente_id = uuid4()
    cliente = MagicMock(spec=models.Cliente)
    cliente.id = cliente_id
    cliente.cliente = "Empresa Teste"

    db = MagicMock()
    # Mock Tarefas query
    mock_tarefa = MagicMock()
    mock_tarefa.id = uuid4()
    mock_tarefa.id_controle = "CTR1"
    mock_tarefa.obrigacao = "DEFIS"
    mock_tarefa.status = "Concluído"
    mock_tarefa.departamento = "Fiscal"
    mock_tarefa.responsavel = "Maria"
    mock_tarefa.acao = "Entrega"
    mock_tarefa.protocolo = "PROTO123"
    mock_tarefa.vencimento = datetime.date(2026, 5, 10)
    mock_tarefa.vencimento_legal = datetime.date(2026, 5, 15)
    mock_tarefa.mes_ano = "05/2026"

    # Mock Protocolo query
    mock_proto = MagicMock()
    mock_proto.id = uuid4()
    mock_proto.protocolo = "PROTO123"
    mock_proto.id_tarefa = "CTR1"
    mock_proto.data = datetime.datetime(2026, 5, 10, 14, 30)
    mock_proto.email = "cliente@empresa.com"
    mock_proto.conf_recto = datetime.datetime(2026, 5, 10, 15, 0)
    mock_proto.wpp_notif = None
    mock_proto.obrigacao = "DEFIS"
    mock_proto.competencia = "05/2026"
    mock_proto.mes_ano = "05/2026"
    mock_proto.tipo_envio = "E-mail"
    mock_proto.vcto = datetime.date(2026, 5, 15)
    mock_proto.status_envio = "Enviado"

    def query_side_effect(*args):
        mock_q = MagicMock()
        target = args[0] if args else None
        if target is models.Cliente:
            mock_q.filter.return_value.first.return_value = cliente
        elif target is models.Tarefa:
            mock_q.filter.return_value.filter.return_value.all.return_value = [mock_tarefa]
            mock_q.filter.return_value.all.return_value = [mock_tarefa]
        elif target is models.Protocolo:
            mock_q.filter.return_value.filter.return_value.all.return_value = [mock_proto]
            mock_q.filter.return_value.all.return_value = [mock_proto]
        elif target is models.HistoricoTarefa or target is getattr(models.HistoricoTarefa, "id_controle", None):
            mock_q.filter.return_value.all.return_value = []
            mock_q.filter.return_value.filter.return_value.all.return_value = []
        elif target is models.Solicitacao:
            mock_q.filter.return_value.all.return_value = []
            mock_q.filter.return_value.filter.return_value.all.return_value = []
        return mock_q

    db.query.side_effect = query_side_effect

    res = montar_panorama_cliente(db, cliente_id, dias=30)
    assert res is not None
    assert res["ok"] is True
    assert res["cliente"] == "Empresa Teste"
    assert len(res["eventos"]) >= 1
    assert res["eventos"][0]["tipo"] == "tarefa"
    assert res["eventos"][0]["titulo"] == "Tarefa: DEFIS"
