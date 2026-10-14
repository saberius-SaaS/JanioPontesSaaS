import pytest
from unittest.mock import patch, AsyncMock
from sqlalchemy import text
import time

from app.models.usuario import Usuario
from app.models.equipe import Equipe, UsuarioEquipe
from app.models.base import Base, gerar_uuid


@pytest.fixture
def mock_chatwoot_metrics():
    """Mock completo das chamadas assíncronas do ChatwootService para isolamento total de rede."""
    with patch("app.routers.central_atendimento.metrics.chatwoot_service") as mock_service:
        # Mock do resumo de relatórios
        mock_service.get_account_report_summary = AsyncMock(return_value={
            "conversations_count": 15,
            "incoming_messages_count": 45,
            "outgoing_messages_count": 50,
            "avg_first_response_time": 120.0,
            "avg_resolution_time": 600.0,
            "resolutions_count": 12
        })
        
        # Mock de conversas abertas (uma normal e uma com SLA crítico > 5 min)
        now_ts = int(time.time())
        mock_service._request = AsyncMock(return_value={
            "data": {
                "payload": [
                    {
                        "id": 101,
                        "status": "open",
                        "waiting_since": now_ts - 400, # 400 segundos de espera (> 300s -> Crítico)
                        "last_activity_at": now_ts - 400,
                        "meta": {
                            "sender": {"name": "Cliente Atrasado", "phone_number": "+5534999990001"},
                            "assignee": {"name": "Operador Fiscal"}
                        },
                        "messages": [{"message_type": "incoming", "created_at": now_ts - 400}]
                    },
                    {
                        "id": 102,
                        "status": "open",
                        "waiting_since": now_ts - 60, # 60 segundos de espera (OK)
                        "last_activity_at": now_ts - 60,
                        "meta": {
                            "sender": {"name": "Cliente Pontual", "phone_number": "+5534999990002"},
                            "assignee": {"name": "Operador Fiscal"}
                        },
                        "messages": [{"message_type": "incoming", "created_at": now_ts - 60}]
                    }
                ]
            }
        })
        
        # Mock de lista de agentes
        mock_service.get_account_agents = AsyncMock(return_value=[
            {
                "id": 10,
                "name": "Maria Fiscal",
                "email": "maria.fiscal@empresa.com.br",
                "avatar_url": ""
            }
        ])
        
        # Mock de resumo por agente
        mock_service.get_agent_report_summary = AsyncMock(return_value={
            "conversations_count": 8,
            "resolutions_count": 7,
            "avg_first_response_time": 95.0
        })
        
        yield mock_service


@pytest.fixture
def admin_user(db):
    """Garante usuário ADMIN com todas as permissões para os testes."""
    if db.bind.dialect.name == "postgresql":
        try:
            db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        except Exception:
            pass
    user = db.query(Usuario).filter(Usuario.email == "admin_test_metrics@saas.com").first()
    if not user:
        user = Usuario(
            id=gerar_uuid(),
            email="admin_test_metrics@saas.com",
            nome="Administrador Geral Teste",
            nivel="ADMIN",
            ativo=True,
            tenant_id=gerar_uuid()
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def test_api_metricas_resumo_admin(client, mock_chatwoot_metrics, admin_user):
    """Valida o endpoint de resumo operacional com cálculo de SLA e alertas críticos para ADMIN."""
    with patch("app.routers.central_atendimento.metrics._obter_usuario_atual", return_value=admin_user):
        response = client.get("/api/central/metricas/resumo?periodo=hoje")
        assert response.status_code == 200
        data = response.json()
        
        assert data["status"] == "success"
        assert data["is_admin"] is True
        assert "kpis" in data
        assert data["kpis"]["total_abertas"] > 0
        assert data["kpis"]["total_resolvidas"] > 0
        assert data["kpis"]["sla_estourado_5min"] > 0
        
        # Alertas de SLA
        assert len(data["alertas_sla"]) > 0
        alerta_critico = data["alertas_sla"][0]
        assert alerta_critico["gravidade"] == "critico"
        assert alerta_critico["cliente_nome"] == "Cliente Atrasado"
        assert "tempo_espera_formatado" in alerta_critico
        
        # Departamentos
        assert len(data["departamentos"]) > 0


def test_api_metricas_atendentes(client, mock_chatwoot_metrics, admin_user):
    """Valida a produtividade agregada por atendente."""
    with patch("app.routers.central_atendimento.metrics._obter_usuario_atual", return_value=admin_user):
        response = client.get("/api/central/metricas/atendentes?periodo=hoje")
        assert response.status_code == 200
        data = response.json()
        
        assert data["status"] == "success"
        assert "atendentes" in data
        assert len(data["atendentes"]) > 0
        agente = data["atendentes"][0]
        assert agente["email"] == "maria.fiscal@empresa.com.br"
        assert agente["conversas_atendidas"] > 0
        assert agente["conversas_resolvidas"] > 0


def test_view_html_metricas_dashboard(client, db):
    """Valida renderização da página HTML do Dashboard Executivo."""
    response = client.get("/atendimento/metricas")
    assert response.status_code == 200
    assert "Painel Executivo de Atendimento" in response.text
    assert "chart-departamentos" in response.text
    assert "tbody-atendentes" in response.text


def test_rbac_usuario_equipe_isolamento(client, mock_chatwoot_metrics, db):
    """
    Valida que um usuário do tipo USER vinculado apenas à equipe Fiscal
    visualiza exclusivamente o departamento Fiscal em suas métricas.
    """
    if db.bind.dialect.name == "postgresql":
        try:
            db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        except Exception:
            pass

    # Cria ou busca equipe Fiscal
    equipe_fiscal = db.query(Equipe).filter(Equipe.departamento == "FISCAL").first()
    if not equipe_fiscal:
        equipe_fiscal = Equipe(
            id=gerar_uuid(),
            nome="Squad Fiscal",
            departamento="FISCAL",
            tenant_id=gerar_uuid()
        )
        db.add(equipe_fiscal)
        db.commit()

    # Cria usuário USER do Fiscal
    user_fiscal = db.query(Usuario).filter(Usuario.email == "operador.fiscal@empresa.com").first()
    if not user_fiscal:
        user_fiscal = Usuario(
            id=gerar_uuid(),
            email="operador.fiscal@empresa.com",
            nome="Operador Fiscal Junior",
            nivel="USER",
            ativo=True,
            tenant_id=equipe_fiscal.tenant_id
        )
        db.add(user_fiscal)
        db.commit()
        
        # Vincula à equipe Fiscal
        assoc = UsuarioEquipe(
            id=gerar_uuid(),
            equipe_id=equipe_fiscal.id,
            usuario_id=user_fiscal.id,
            tenant_id=equipe_fiscal.tenant_id
        )
        db.add(assoc)
        db.commit()

    # Sobrescreve o usuário obtido no mock do cookie/sessão
    with patch("app.routers.central_atendimento.metrics._obter_usuario_atual", return_value=user_fiscal):
        response = client.get("/api/central/metricas/resumo?periodo=hoje")
        assert response.status_code == 200
        data = response.json()
        assert data["is_admin"] is False
        
        # Apenas 1 departamento (Fiscal) retornado
        assert len(data["departamentos"]) == 1
        assert data["departamentos"][0]["area_key"] == "FISCAL"


def test_api_metricas_resolvidas_e_frt_tempo_real(client, admin_user):
    """
    Valida que, mesmo quando o resumo oficial (Sidekiq/Reports do Chatwoot) retorna zerado,
    o sistema calcula com precisão as resoluções e o FRT a partir das conversas reais.
    """
    now_ts = int(time.time())
    with patch("app.routers.central_atendimento.metrics.chatwoot_service") as mock_service, \
         patch("app.routers.central_atendimento.metrics._obter_usuario_atual", return_value=admin_user):
        
        # Chatwoot summary retorna zerado
        mock_service.get_account_report_summary = AsyncMock(return_value={
            "conversations_count": 0,
            "resolutions_count": 0,
            "avg_first_response_time": 0.0,
            "avg_resolution_time": 0.0
        })
        
        # Conversas abertas e resolvidas retornadas pela API do Chatwoot
        async def mock_request(method, endpoint, data=None, account_id=None):
            if "status=open" in endpoint:
                return {
                    "data": {
                        "meta": {"count": 1},
                        "payload": [{
                            "id": 201,
                            "status": "open",
                            "created_at": now_ts - 120,
                            "first_reply_created_at": now_ts - 60, # 60 segundos FRT
                            "messages": []
                        }]
                    }
                }
            elif "status=resolved" in endpoint:
                return {
                    "data": {
                        "meta": {"count": 1},
                        "payload": [{
                            "id": 202,
                            "status": "resolved",
                            "created_at": now_ts - 300,
                            "last_activity_at": now_ts - 10,
                            "first_reply_created_at": now_ts - 240, # 60 segundos FRT
                            "messages": []
                        }]
                    }
                }
            return {"data": {"payload": []}}
            
        mock_service._request = AsyncMock(side_effect=mock_request)
        
        response = client.get("/api/central/metricas/resumo?periodo=hoje")
        assert response.status_code == 200
        data = response.json()
        
        assert data["status"] == "success"
        # Total resolvidas hoje deve ser maior que 0
        assert data["kpis"]["total_resolvidas"] > 0
        # FRT médio calculado
        assert data["kpis"]["tempo_medio_primeira_resposta"] != "0s"


def test_template_enviado_nao_conta_como_atraso_sla(client, admin_user):
    """
    Garante que conversas com template de início enviado (sem resposta/OK do cliente)
    NÃO sejam computadas pelo SLA como atraso/estouro, mesmo se criadas há mais de 5 minutos.
    """
    now_ts = int(time.time())
    
    with patch("app.routers.central_atendimento.metrics.chatwoot_service") as mock_service, \
         patch("app.routers.central_atendimento.metrics._obter_usuario_atual", return_value=admin_user):
        
        mock_service.get_account_report_summary = AsyncMock(return_value={
            "conversations_count": 1,
            "resolutions_count": 0,
            "avg_first_response_time": 0.0,
            "avg_resolution_time": 0.0
        })
        
        async def mock_request(method, endpoint, data=None, account_id=None):
            if "status=open" in endpoint:
                return {
                    "data": {
                        "payload": [{
                            "id": 999,
                            "status": "open",
                            "waiting_since": now_ts - 600, # 10 minutos (ultrapassaria 5min se fosse do cliente)
                            "last_activity_at": now_ts - 600,
                            "unread_count": 0,
                            "meta": {
                                "sender": {"name": "Cliente Outbound", "phone_number": "+5534999990099"},
                                "assignee": {"name": "Atendente"}
                            },
                            "messages": [
                                {
                                    "id": 5001,
                                    "message_type": "outgoing",
                                    "content": "📱 [WhatsApp Enviado]\nTemplate: inicio_conversa\nParâmetros: Cliente",
                                    "content_attributes": {"is_template_log": True},
                                    "created_at": now_ts - 600
                                }
                            ]
                        }]
                    }
                }
            return {"data": {"payload": []}}
            
        mock_service._request = AsyncMock(side_effect=mock_request)
        
        response = client.get("/api/central/metricas/resumo?periodo=hoje")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        
        # O alerta de SLA NÃO deve incluir a conversa com template enviado
        assert len(data["alertas_sla"]) == 0
        assert data["kpis"]["sla_estourado_5min"] == 0
        assert data["kpis"]["sla_em_alerta_3min"] == 0


