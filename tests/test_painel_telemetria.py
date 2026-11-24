"""
Testes automatizados para a Telemetria e Recursos Estruturais do Painel de Gestão.
Garante isolamento total (sem chamadas HTTP) e execução síncrona via asyncio.run().
"""
import asyncio
import uuid
from unittest.mock import patch, AsyncMock
import pytest

from app.models.usuario import Usuario
from app.models.tenant import Tenant
from app.services.painel_telemetria_service import obter_telemetria_recursos


def test_obter_telemetria_recursos_retorno_valido(db):
    """Valida a estrutura de retorno da telemetria de recursos com tenant e usuário mockados."""
    # Criar tenant e usuário para o teste
    tenant = Tenant(id=uuid.uuid4(), razao_social="Tenant Teste", ativo=True)
    db.add(tenant)
    db.commit()

    user = Usuario(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        nome="Admin Teste",
        email="admin@teste.com",
        nivel="ADMIN",
        ativo=True
    )
    db.add(user)
    db.commit()

    with patch("app.services.painel_telemetria_service.calcular_resumo_operacional", new_callable=AsyncMock) as mock_resumo:
        mock_resumo.return_value = {
            "status": "success",
            "kpis": {
                "total_abertas": 3,
                "total_resolvidas": 10,
                "total_periodo": 13,
                "sla_estourado_5min": 0,
                "sla_em_alerta_3min": 1,
                "tempo_medio_primeira_resposta": "45s",
                "tempo_medio_resolucao": "12m"
            }
        }

        # Execução síncrona obrigatória (P0)
        resultado = asyncio.run(obter_telemetria_recursos(db, user))

        assert isinstance(resultado, dict)
        assert "whatsapp" in resultado
        assert "central" in resultado
        assert "ia" in resultado
        assert "banco_capacidade" in resultado
        assert "eficiencia_mensal" in resultado

        # Validar WhatsApp Meta
        assert resultado["whatsapp"]["cota_diaria"] == 1000
        assert resultado["whatsapp"]["status"] in ("ESTAVEL", "ATENCAO", "CRITICO")

        # Validar Central & SLA
        assert resultado["central"]["abertas"] == 3
        assert resultado["central"]["resolvidas_hoje"] == 10
        assert resultado["central"]["taxa_cumprimento_sla"] == 100.0

        # Validar IA Gemini
        assert resultado["ia"]["modelo_triage"] == "gemini-3.8-flash"
        assert resultado["ia"]["modelo_cfo"] == "gemini-3.5-flash-lite"
