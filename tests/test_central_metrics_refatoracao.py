import pytest
import asyncio
import time
from unittest.mock import AsyncMock, MagicMock

from app.services.central_atendimento.metrics_aggregator import (
    SLA_CRITICO_SEGUNDOS,
    SLA_ALERTA_SEGUNDOS,
    _obter_timestamps_periodo,
    _formatar_tempo_segundos,
    _extrair_dados_summary,
    _calcular_frt_conversa,
    _analisar_sla_conversa,
    calcular_resumo_operacional,
    calcular_metricas_atendentes
)
from app.routers.central_atendimento.metrics import (
    obter_resumo_metricas,
    obter_metricas_atendentes,
    router as metrics_router
)


def test_formatar_tempo_segundos():
    assert _formatar_tempo_segundos(0) == "0s"
    assert _formatar_tempo_segundos(-5) == "0s"
    assert _formatar_tempo_segundos(45) == "45s"
    assert _formatar_tempo_segundos(60) == "1 min"
    assert _formatar_tempo_segundos(150) == "2 min"
    assert _formatar_tempo_segundos(3600) == "1h"
    assert _formatar_tempo_segundos(3660) == "1h 1m"


def test_obter_timestamps_periodo():
    for p in ("hoje", "7d", "30d", "mes", "custom"):
        since_ts, until_ts = _obter_timestamps_periodo(p)
        assert isinstance(since_ts, int)
        assert isinstance(until_ts, int)
        assert until_ts >= since_ts


def test_extrair_dados_summary():
    # Teste de lista
    raw_list = [{"metric": "conversations_count", "value": 10}]
    assert _extrair_dados_summary(raw_list) == {"conversations_count": 10}

    # Teste de aninhamento em data
    raw_dict = {"data": {"conversations_count": 25}}
    assert _extrair_dados_summary(raw_dict) == {"conversations_count": 25}

    # Teste de aninhamento em payload
    raw_payload = {"payload": {"resolutions_count": 15}}
    assert _extrair_dados_summary(raw_payload) == {"resolutions_count": 15}

    # Teste inválido
    assert _extrair_dados_summary(None) == {}
    assert _extrair_dados_summary("string") == {}


def test_calcular_frt_conversa():
    # Com first_reply_created_at
    conv_com_frt = {
        "created_at": 1000,
        "first_reply_created_at": 1120
    }
    assert _calcular_frt_conversa(conv_com_frt) == 120.0

    # Com mensagens
    conv_com_msgs = {
        "messages": [
            {"message_type": "incoming", "created_at": 2000},
            {"message_type": "outgoing", "created_at": 2090}
        ]
    }
    assert _calcular_frt_conversa(conv_com_msgs) == 90.0

    # Inválido
    assert _calcular_frt_conversa({}) is None
    assert _calcular_frt_conversa("invalido") is None


def test_analisar_sla_conversa():
    now_ts = int(time.time())
    
    # Conversa crítica (> 300s)
    conv_critica = {
        "id": 991,
        "status": "open",
        "last_activity_at": now_ts - 400,
        "meta": {
            "sender": {"name": "Cliente Esperando", "phone_number": "+5534999991111"},
            "assignee": {"name": "Atendente Fiscal"}
        },
        "messages": [
            {"message_type": "incoming", "created_at": now_ts - 400}
        ]
    }
    alerta = _analisar_sla_conversa(conv_critica, "FISCAL", 1)
    assert alerta is not None
    assert alerta["gravidade"] == "critico"
    assert alerta["conversa_id"] == 991
    assert alerta["tempo_espera_segundos"] >= 400

    # Conversa com template enviado (não deve alertar)
    conv_template = {
        "id": 992,
        "status": "open",
        "messages": [
            {
                "message_type": "outgoing",
                "content": "[WhatsApp Enviado] Template: boas_vindas",
                "created_at": now_ts - 500
            }
        ]
    }
    assert _analisar_sla_conversa(conv_template, "FISCAL", 1) is None


def test_calcular_resumo_operacional_vazio():
    res = asyncio.run(calcular_resumo_operacional({}, periodo="hoje", user_is_admin=False))
    assert res["status"] == "success"
    assert res["is_admin"] is False
    assert res["kpis"]["total_abertas"] == 0
    assert res["alertas_sla"] == []
    assert res["departamentos"] == []


def test_calcular_resumo_operacional_com_mock():
    mock_chatwoot = MagicMock()
    mock_chatwoot.get_account_report_summary = AsyncMock(return_value={
        "conversations_count": 5,
        "resolutions_count": 4,
        "avg_first_response_time": 60.0,
        "avg_resolution_time": 300.0
    })
    mock_chatwoot._request = AsyncMock(return_value={
        "data": {
            "payload": []
        }
    })

    contas = {"FISCAL": 1}
    res = asyncio.run(calcular_resumo_operacional(contas, periodo="hoje", user_is_admin=True, chatwoot_svc=mock_chatwoot))
    assert res["status"] == "success"
    assert res["is_admin"] is True
    assert res["kpis"]["total_periodo"] == 5
    assert len(res["departamentos"]) == 1
    assert res["departamentos"][0]["area_key"] == "FISCAL"


def test_calcular_metricas_atendentes_com_mock():
    mock_chatwoot = MagicMock()
    mock_chatwoot.get_account_agents = AsyncMock(return_value=[
        {"id": 1, "name": "Operador Um", "email": "operador1@empresa.com.br", "avatar_url": ""}
    ])
    mock_chatwoot._request = AsyncMock(return_value={"data": {"payload": []}})
    mock_chatwoot.get_agent_report_summary = AsyncMock(return_value={
        "conversations_count": 10,
        "resolutions_count": 8,
        "avg_first_response_time": 45.0
    })

    contas = {"CONTABIL": 2}
    res = asyncio.run(calcular_metricas_atendentes(contas, periodo="hoje", user_is_admin=False, chatwoot_svc=mock_chatwoot))
    assert res["status"] == "success"
    assert len(res["atendentes"]) == 1
    agente = res["atendentes"][0]
    assert agente["nome"] == "Operador Um"
    assert agente["conversas_atendidas"] == 10
