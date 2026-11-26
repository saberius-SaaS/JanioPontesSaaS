"""
Testes de Integração das Rotas de Planejamento Tributário.
Valida rigorosamente:
1. Bloqueio de acesso 403 Forbidden para usuários não-ADMINs.
2. Acesso liberado para ADMINs e MASTERs.
3. Geração do comparativo de carga tributária a partir dos dados do dossiê/balancete.
4. Análise de submodalidades trimestrais (Trimestral vs Estimativa Anual).
5. Simulação rápida manual.
Totalmente isolado de rede externa e execução ultrarrápida (< 500ms).
"""
import pytest
import uuid
from app.models.tenant import Tenant
from app.models.cliente import Cliente
from app.models.usuario import Usuario
from app.models.reforma_tributaria import ClienteDossieReforma
from app.api.deps import require_login


@pytest.fixture
def ambiente_planejamento(db):
    """Cria tenant, admin, usuário comum e cliente."""
    sufixo = uuid.uuid4().hex[:6]
    tenant = Tenant(
        id=uuid.uuid4(),
        razao_social=f"Escritório Fiscal Modelo {sufixo}",
        cnpj=f"{uuid.uuid4().int % 100000000:08d}000199",
        ativo=True
    )
    db.add(tenant)
    db.commit()

    admin = Usuario(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        nome="Admin Tributário",
        email=f"admin_{sufixo}@escritorio.com",
        nivel="ADMIN",
        ativo=True
    )
    db.add(admin)

    usuario_comum = Usuario(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        nome="Assistente Operacional",
        email=f"operador_{sufixo}@escritorio.com",
        nivel="OPERACIONAL",
        ativo=True
    )
    db.add(usuario_comum)

    cliente = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        cliente="Tech Consulting Software LTDA",
        cnpj=f"{uuid.uuid4().int % 100000000:08d}000177",
        regime="LUCRO PRESUMIDO",
        status="ATIVO"
    )
    db.add(cliente)
    db.commit()

    return {
        "tenant": tenant,
        "admin": admin,
        "usuario_comum": usuario_comum,
        "cliente": cliente
    }


def test_bloqueio_usuario_nao_admin(client, ambiente_planejamento):
    """Garante que usuários que não são ADMIN nem MASTER recebem 403 Forbidden em todos os endpoints."""
    operador = ambiente_planejamento["usuario_comum"]
    cliente = ambiente_planejamento["cliente"]
    client.app.dependency_overrides[require_login] = lambda: operador

    # 1. GET comparativo
    resp = client.get(f"/api/planejamento-tributario/{cliente.id}/comparativo")
    assert resp.status_code == 403
    assert "restrito a administradores" in resp.json()["detail"]

    # 2. POST submodalidades trimestrais
    resp2 = client.post(
        f"/api/planejamento-tributario/{cliente.id}/submodalidades-trimestrais",
        json={"trimestres": [{"trimestre": 1, "receita_bruta": 100000.0}]}
    )
    assert resp2.status_code == 403

    # 3. POST simulação rápida
    resp3 = client.post(
        "/api/planejamento-tributario/simulacao-rapida",
        json={"receita_bruta_anual": 500000.0, "despesas_pessoal_anual": 150000.0}
    )
    assert resp3.status_code == 403

    # 4. GET parecer-pdf
    resp4 = client.get(f"/api/planejamento-tributario/{cliente.id}/parecer-pdf")
    assert resp4.status_code == 403



def test_comparativo_cliente_nao_encontrado(client, ambiente_planejamento):
    """Garante 404 para cliente inexistente."""
    admin = ambiente_planejamento["admin"]
    client.app.dependency_overrides[require_login] = lambda: admin

    uuid_aleatorio = uuid.uuid4()
    resp = client.get(f"/api/planejamento-tributario/{uuid_aleatorio}/comparativo")
    assert resp.status_code == 404


def test_comparativo_cliente_sem_dados(client, ambiente_planejamento):
    """Retorna status SEM_DADOS quando o cliente ainda não tem balancetes ou relatórios postados."""
    admin = ambiente_planejamento["admin"]
    cliente = ambiente_planejamento["cliente"]
    client.app.dependency_overrides[require_login] = lambda: admin

    resp = client.get(f"/api/planejamento-tributario/{cliente.id}/comparativo")
    assert resp.status_code == 200
    dados = resp.json()
    assert dados["status"] == "SEM_DADOS"
    assert "Nenhum balancete ou relatório" in dados["mensagem"]


def test_comparativo_cliente_com_dossie_sucesso(client, db, ambiente_planejamento):
    """Gera o comparativo com sucesso a partir dos dados consolidados na coleta (dossiê)."""
    admin = ambiente_planejamento["admin"]
    cliente = ambiente_planejamento["cliente"]
    client.app.dependency_overrides[require_login] = lambda: admin

    dossie = ClienteDossieReforma(
        tenant_id=cliente.tenant_id,
        cliente_id=cliente.id,
        faturamento_anual_total=1_200_000.0,
        despesas_folha_salarios=360_000.0,  # 30% folha -> Fator R >= 28%
        compras_insumos_com_credito=200_000.0,
        aliquota_iss_atual=5.0,
        cnae_principal="6201-5/01"  # TI / Serviços intelectuais
    )
    db.add(dossie)
    db.commit()

    resp = client.get(f"/api/planejamento-tributario/{cliente.id}/comparativo?ano_atual=2026&ano_seguinte=2027&crescimento_pct=5.0")
    assert resp.status_code == 200
    dados = resp.json()
    assert dados["status"] == "SUCESSO"
    assert dados["origem_dados"] == "DOSSIE_COLETA"
    assert "quadro_ano_atual" in dados
    assert "quadro_ano_seguinte" in dados
    assert "analise_evolutiva" in dados
    assert dados["analise_evolutiva"]["ano_atual"] == 2026
    assert dados["analise_evolutiva"]["ano_seguinte"] == 2027
    assert "SIMPLES_NACIONAL" in dados["cenarios"]
    assert dados["dados_base"]["fator_r"] == 0.30


def test_submodalidades_trimestrais_sucesso(client, ambiente_planejamento):
    """Valida a rota de análise das submodalidades trimestrais do Lucro Real."""
    admin = ambiente_planejamento["admin"]
    cliente = ambiente_planejamento["cliente"]
    client.app.dependency_overrides[require_login] = lambda: admin

    payload = {
        "trimestres": [
            {"trimestre": 1, "receita_bruta": 500_000.0, "lucro_liquido_contabil": 100_000.0},
            {"trimestre": 2, "receita_bruta": 400_000.0, "lucro_liquido_contabil": -50_000.0},
            {"trimestre": 3, "receita_bruta": 600_000.0, "lucro_liquido_contabil": 80_000.0},
            {"trimestre": 4, "receita_bruta": 700_000.0, "lucro_liquido_contabil": 120_000.0}
        ],
        "tipo_atividade": "SERVICOS_GERAIS"
    }

    resp = client.post(f"/api/planejamento-tributario/{cliente.id}/submodalidades-trimestrais", json=payload)
    assert resp.status_code == 200
    resultado = resp.json()
    assert resultado["status"] == "SUCESSO"
    assert "ESTIMATIVA" in resultado["modalidade_recomendada"]
    assert resultado["houve_prejuizo_trimestral"] is True
    assert len(resultado["detalhes_por_trimestre"]) == 4


def test_simulacao_rapida_manual_sucesso(client, ambiente_planejamento):
    """Valida a rota de simulação rápida manual."""
    admin = ambiente_planejamento["admin"]
    client.app.dependency_overrides[require_login] = lambda: admin

    payload = {
        "receita_bruta_anual": 800_000.0,
        "despesas_pessoal_anual": 240_000.0,
        "tipo_atividade": "COMERCIO"
    }
    resp = client.post("/api/planejamento-tributario/simulacao-rapida", json=payload)
    assert resp.status_code == 200
    dados = resp.json()
    assert dados["status"] == "SUCESSO"
    assert "SIMPLES_NACIONAL" in dados["cenarios"]


def test_baixar_parecer_pdf_sem_dados_retorna_400(client, ambiente_planejamento):
    """Garante erro 400 amigável caso a empresa não tenha balancete ou dossiê com faturamento."""
    admin = ambiente_planejamento["admin"]
    cliente = ambiente_planejamento["cliente"]
    client.app.dependency_overrides[require_login] = lambda: admin

    resp = client.get(f"/api/planejamento-tributario/{cliente.id}/parecer-pdf")
    assert resp.status_code == 400
    assert "Nenhum dado de faturamento" in resp.json()["detail"]


def test_baixar_parecer_pdf_sucesso(client, ambiente_planejamento, db):
    """Valida o streaming bem-sucedido do arquivo PDF com headers corretos."""
    admin = ambiente_planejamento["admin"]
    cliente = ambiente_planejamento["cliente"]
    client.app.dependency_overrides[require_login] = lambda: admin

    dossie = ClienteDossieReforma(
        id=uuid.uuid4(),
        tenant_id=cliente.tenant_id,
        cliente_id=cliente.id,
        faturamento_anual_total=1_500_000.0,
        despesas_folha_salarios=450_000.0,
        compras_insumos_com_credito=300_000.0,
        cnae_principal="6201-5/01",
        aliquota_iss_atual=5.0,
        aliquota_icms_media_atual=4.0
    )
    db.add(dossie)
    db.commit()

    resp = client.get(f"/api/planejamento-tributario/{cliente.id}/parecer-pdf?ano_atual=2026&ano_seguinte=2027&crescimento_pct=5.0")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert "parecer_comparativo_regimes_" in resp.headers.get("content-disposition", "")
    assert resp.content.startswith(b"%PDF-")

