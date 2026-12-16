"""
Testes de integração das rotas do módulo de Reforma Tributária.
Totalmente isolado de rede externa e com tempo de execução estritamente < 0.50s por teste.
"""
import pytest
import uuid
from datetime import datetime
from unittest.mock import patch

from app.models.tenant import Tenant
from app.models.cliente import Cliente
from app.models.usuario import Usuario
from app.models.reforma_tributaria import ParametrosReforma, ClienteDossieReforma, SimulacaoReforma


@pytest.fixture
def ambiente_reforma(db):
    """Cria tenant, usuário admin e cliente para os testes de rota."""
    sufixo = uuid.uuid4().hex[:6]
    tenant = Tenant(
        id=uuid.uuid4(),
        razao_social=f"Escritório Contábil Modelo {sufixo}",
        cnpj=f"{uuid.uuid4().int % 100000000:08d}000199",
        ativo=True
    )
    db.add(tenant)
    db.commit()

    admin = Usuario(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        nome="Contador Responsável",
        email=f"admin_{sufixo}@escritorio.com",
        nivel="ADMIN",
        ativo=True
    )
    db.add(admin)

    cliente = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        cliente="Clínica Médica Santa Helena LTDA",
        cnpj=f"{uuid.uuid4().int % 100000000:08d}000188",
        regime="LUCRO PRESUMIDO",
        status="ATIVO"
    )
    db.add(cliente)
    db.commit()

    return {
        "tenant": tenant,
        "admin": admin,
        "cliente": cliente
    }


def test_get_pagina_reforma_tributaria(client, db, ambiente_reforma):
    """Garante que a página principal é renderizada com status 200, tanto vazia quanto com snapshots."""
    admin = ambiente_reforma["admin"]
    cliente = ambiente_reforma["cliente"]
    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    # 1. Renderização sem snapshots prévios
    response = client.get("/reforma-tributaria")
    assert response.status_code == 200
    assert "Reforma Tributária" in response.text
    assert "Clínica Médica Santa Helena" in response.text

    # 2. Renderização com snapshot histórico persistido (garante que tabela de histórico renderiza sem erro 500)
    simulacao = SimulacaoReforma(
        tenant_id=admin.tenant_id,
        cliente_id=cliente.id,
        versao=1,
        titulo="Diagnóstico Modelo",
        regime_apurado="LUCRO PRESUMIDO",
        cenario_aplicado="BASE",
        dados_entrada_snapshot={"faturamento": 2500000.0},
        resultado_consolidado={
            "carga_atual_anual": 264107.94,
            "carga_nova_anual": 642261.02,
            "variacao_percentual": 143.18
        },
        cronograma_transicao=[],
        memoria_calculo=[],
        liberado_portal_cliente=True,
        homologado_por="Contador Responsável",
        homologado_em=datetime.now()
    )
    db.add(simulacao)
    db.commit()

    response_com_snap = client.get("/reforma-tributaria")
    assert response_com_snap.status_code == 200
    assert "Diagnóstico Modelo" in response_com_snap.text
    assert "Liberado" in response_com_snap.text
    assert "Homologado" in response_com_snap.text


def test_get_dados_cliente_com_e_sem_dossie(client, db, ambiente_reforma):
    """Testa busca de cliente novo e com dossiê persistido."""
    admin = ambiente_reforma["admin"]
    cliente = ambiente_reforma["cliente"]

    from app.api.deps import require_login
    from app.services.cnpj_service import CNPJService
    from unittest.mock import AsyncMock
    client.app.dependency_overrides[require_login] = lambda: admin

    # Mock explícito de CNPJService para garantir zero requisições HTTP reais e tempo < 0.5s
    with patch.object(CNPJService, "consultar_cnpj", new_callable=AsyncMock) as mock_cnpj:
        mock_cnpj.return_value = None

        # 1. Sem dossiê
        res1 = client.get(f"/reforma-tributaria/cliente/{cliente.id}")
        assert res1.status_code == 200
        data1 = res1.json()
        assert data1["cliente"]["razao_social"] == cliente.cliente
        assert data1["dossie"] is None

        # 2. Criar dossiê prévio com CNAE já definido
        dossie = ClienteDossieReforma(
            tenant_id=admin.tenant_id,
            cliente_id=cliente.id,
            cnae_principal="8610-1/01",
            setor_atuacao="SAUDE",
            regime_apurado="LUCRO PRESUMIDO",
            faturamento_anual_total=2500000.0,
            faturamento_servicos=2500000.0,
            compras_insumos_com_credito=400000.0,
            despesas_folha_salarios=900000.0
        )
        db.add(dossie)
        db.commit()

        res2 = client.get(f"/reforma-tributaria/cliente/{cliente.id}")
        assert res2.status_code == 200
        data2 = res2.json()
        assert data2["dossie"] is not None
        assert data2["dossie"]["faturamento_anual_total"] == 2500000.0
        assert data2["cliente"]["cnae"] == "8610-1/01"


def test_post_simular_reforma(client, db, ambiente_reforma):
    """Testa simulação de apuração em tempo real via endpoint."""
    admin = ambiente_reforma["admin"]
    cliente = ambiente_reforma["cliente"]

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    payload = {
        "cliente_id": str(cliente.id),
        "regime": "LUCRO PRESUMIDO",
        "setor_chave": "SAUDE",
        "cnae": "8610-1/01",
        "faturamento_servicos": 3000000.0,
        "faturamento_produtos": 0.0,
        "compras_insumos_com_credito": 500000.0,
        "despesas_folha_salarios": 1200000.0,
        "percentual_b2b": 80.0,
        "percentual_compras_simples": 15.0,
        "aliquota_iss_atual": 5.0,
        "aliquota_icms_atual": 0.0
    }

    response = client.post("/reforma-tributaria/simular", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["enquadramento_setorial"]["percentual_reducao"] == 60.0
    assert "cronograma_transicao" in data
    assert len(data["cronograma_transicao"]) == 8
    assert "memorial_auditavel" in data
    assert len(data["memorial_auditavel"]["passos"]) == 7



def test_post_salvar_dossie_continuo(client, db, ambiente_reforma):
    """Testa salvar e atualizar dossiê contínuo para colaboração de equipe."""
    admin = ambiente_reforma["admin"]
    cliente = ambiente_reforma["cliente"]

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    payload = {
        "cliente_id": str(cliente.id),
        "regime_apurado": "SIMPLES NACIONAL",
        "setor_atuacao": "SERVICOS_GERAIS",
        "faturamento_anual_total": 1800000.0,
        "faturamento_servicos": 1800000.0,
        "faturamento_produtos": 0.0,
        "compras_insumos_com_credito": 350000.0,
        "despesas_folha_salarios": 450000.0,
        "percentual_b2b": 60.0,
        "percentual_b2c": 40.0,
        "percentual_compras_simples": 20.0
    }

    # Salva primeira vez
    res1 = client.post("/reforma-tributaria/salvar-dossie", json=payload)
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1["status"] == "SUCESSO"
    dossie_id = data1["dossie_id"]

    # Atualiza dossiê
    payload["faturamento_anual_total"] = 2000000.0
    res2 = client.post("/reforma-tributaria/salvar-dossie", json=payload)
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["dossie_id"] == dossie_id


def test_post_salvar_snapshot_e_governanca(client, db, ambiente_reforma):
    """Testa salvar snapshot imutável, toggle para o Portal do Cliente e homologação."""
    admin = ambiente_reforma["admin"]
    cliente = ambiente_reforma["cliente"]

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    # 1. Salvar snapshot
    payload_snapshot = {
        "cliente_id": str(cliente.id),
        "titulo": "Parecer Tributário de Abertura",
        "regime_apurado": "LUCRO PRESUMIDO",
        "cenario_aplicado": "BASE",
        "dados_entrada_snapshot": {"faturamento_servicos": 3000000.0},
        "resultado_consolidado": {
            "resumo": {
                "tributo_atual": 427500.0,
                "tributo_reforma": 318000.0
            }
        },
        "cronograma_transicao": [],
        "memoria_calculo": [],
        "status_aprovacao": "RASCUNHO"
    }

    res_snap = client.post("/reforma-tributaria/salvar-snapshot", json=payload_snapshot)
    assert res_snap.status_code == 200
    data_snap = res_snap.json()
    snap_id = data_snap["snapshot_id"]
    assert data_snap["versao"] == 1

    # 2. Toggle Portal do Cliente
    res_toggle = client.post(f"/reforma-tributaria/simulacao/{snap_id}/toggle-portal")
    assert res_toggle.status_code == 200
    assert res_toggle.json()["liberado_portal"] is True

    # 3. Homologar Parecer
    res_homologa = client.post(f"/reforma-tributaria/simulacao/{snap_id}/homologar")
    assert res_homologa.status_code == 200
    data_h = res_homologa.json()
    assert data_h["status"] == "SUCESSO"
    assert data_h["status_aprovacao"] == "HOMOLOGADO_ADMIN"
    assert data_h["homologado_por"] == str(admin.id)


def test_salvar_snapshot_com_aliases_frontend(client, db, ambiente_reforma):
    """Garante que o backend aceite o payload formatado pelo frontend com dados_entrada, resultado_apuracao, etc."""
    admin = ambiente_reforma["admin"]
    cliente = ambiente_reforma["cliente"]

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    payload_frontend = {
        "cliente_id": str(cliente.id),
        "titulo": "Parecer de Impacto Tributário - 22/10/2026",
        "dados_entrada": {
            "receita": "2937796.87",
            "folha": "66497.24",
            "insumos": "679576.81",
            "aliquota_atual": "8.99"
        },
        "resultado_apuracao": {
            "resumo": {
                "regime": "SIMPLES NACIONAL",
                "cenario": "BASE",
                "tributo_atual_anual": 264107.94,
                "tributo_futuro_anual": 730482.29
            },
            "cronograma_transicao": [
                {"ano": 2026, "aliquota_cbs_percentual": 0.9, "aliquota_ibs_percentual": 0.1, "valor_estimado_tributo": 264107.94}
            ],
            "memorial_auditavel": {
                "passos": [
                    {"passo": 1, "titulo": "Base de Cálculo", "subtotal": "R$ 2.937.796,87"}
                ]
            }
        }
    }

    res = client.post("/reforma-tributaria/salvar-snapshot", json=payload_frontend)
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SUCESSO"
    assert "snapshot_id" in data
    assert data["versao"] >= 1



def test_post_sincronizar_normas_endpoint(client, db, ambiente_reforma):
    """Testa endpoint de sincronização normativa oficial."""
    admin = ambiente_reforma["admin"]

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    payload = {"forcar_revisao": True}
    res = client.post("/reforma-tributaria/sincronizar-normas", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "versao" in data
    assert "clientes_impactados_total" in data
    assert data["aliquota_cbs"] == 10.5
    assert data["aliquota_ibs"] == 17.7
    assert data["aliquota_iva_padrao"] == 28.2

    # Simulação sem enviar aliquota_padrao_reforma deve usar os parâmetros sincronizados (CBS 10,5% + IBS 17,7% = 28,2%)
    res_sim = client.post("/reforma-tributaria/simular", json={
        "regime": "LUCRO PRESUMIDO",
        "setor_chave": "GERAL",
        "faturamento_servicos": 1000000.0,
        "aliquota_iss_atual": 5.0
    })
    assert res_sim.status_code == 200
    sim_data = res_sim.json()
    assert sim_data["detalhamento_futuro"]["aliquota_cbs"] == 10.5
    assert sim_data["detalhamento_futuro"]["aliquota_ibs"] == 17.7
    assert sim_data["detalhamento_futuro"]["aliquota_padrao"] == 28.2
    ano_2027 = next(p for p in sim_data["cronograma_transicao"] if p["ano"] == 2027)
    assert ano_2027["aliquota_cbs_percentual"] == 10.4
    assert ano_2027["aliquota_ibs_percentual"] == 0.1
    ano_2028 = next(p for p in sim_data["cronograma_transicao"] if p["ano"] == 2028)
    assert ano_2028["aliquota_cbs_percentual"] == 10.4
    assert ano_2028["aliquota_ibs_percentual"] == 0.1


def test_consultar_normas_ia_e_confirmar_customizado(client, db, ambiente_reforma, monkeypatch):
    """Testa consulta prévia de normas (mockada, sem rede) e confirmação com valores revisados."""
    admin = ambiente_reforma["admin"]

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    async def _mock_consultar(pacote_base, atuais):
        return {
            "versao": "2026.4-IA",
            "titulo": "Resolução SF Mockada",
            "fonte_normativa": "Senado Federal (Mock)",
            "aliquota_cbs": 11.00,
            "aliquota_ibs": 17.50,
            "aliquota_total_padrao": 28.50,
            "aliquota_otimista": 26.50,
            "aliquota_estressada": 30.00,
            "resumo_alteracoes": ["Ajuste simulado de CBS para 11,00%."],
            "origem_busca": "IA_LEGISLATIVA",
            "materias_senado_encontradas": 1,
        }

    monkeypatch.setattr(
        "app.services.reforma_tributaria.normative_sync_service.consultar_normas_oficiais_ia",
        _mock_consultar,
    )

    res_previa = client.get("/reforma-tributaria/consultar-normas-ia")
    assert res_previa.status_code == 200
    previa = res_previa.json()
    assert previa["status"] == "PREVIA"
    assert previa["proposta"]["aliquota_cbs"] == 11.0
    assert previa["proposta"]["aliquota_total_padrao"] == 28.5

    res_sync = client.post("/reforma-tributaria/sincronizar-normas", json={
        "aliquota_cbs": 11.0,
        "aliquota_ibs": 17.5,
        "aliquota_otimista": 26.5,
        "aliquota_estressada": 30.0,
        "versao": "2026.4-IA",
    })
    assert res_sync.status_code == 200
    assert res_sync.json()["aliquota_iva_padrao"] == 28.5

    res_sim = client.post("/reforma-tributaria/simular", json={
        "regime": "LUCRO PRESUMIDO",
        "setor_chave": "GERAL",
        "faturamento_servicos": 1000000.0,
        "aliquota_iss_atual": 5.0,
    })
    assert res_sim.status_code == 200
    assert res_sim.json()["detalhamento_futuro"]["aliquota_cbs"] == 11.0
    assert res_sim.json()["detalhamento_futuro"]["aliquota_padrao"] == 28.5


def test_get_baixar_parecer_pdf(client, db, ambiente_reforma):
    """Testa geração e streaming do PDF do parecer formal."""
    admin = ambiente_reforma["admin"]
    cliente = ambiente_reforma["cliente"]

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    # Criar simulação
    snapshot = SimulacaoReforma(
        tenant_id=admin.tenant_id,
        cliente_id=cliente.id,
        versao=1,
        titulo="Parecer Oficial",
        regime_apurado="LUCRO PRESUMIDO",
        cenario_aplicado="BASE",
        dados_entrada_snapshot={"cnae": "8610-1/01"},
        resultado_consolidado={
            "resumo": {
                "faturamento_anual": 3000000.0,
                "tributo_atual_anual": 427500.0,
                "carga_atual_percentual": 14.25,
                "tributo_futuro_anual": 318000.0,
                "carga_futura_percentual": 10.60,
                "variacao_nominal_anual": -109500.0,
                "variacao_percentual_imposto": -25.61
            },
            "indicadores_credito": {
                "termometro_folha": {"classificacao_risco": "ALTO_RISCO", "diagnostico": "Folha sem crédito."},
                "ponto_equilibrio": {"compras_necessarias_break_even": 500000.0, "percentual_compras_sobre_receita": 16.67}
            }
        },
        cronograma_transicao=[
            {"ano": 2026, "descricao": "Teste 2026", "aliquota_cbs_percentual": 0.9, "aliquota_ibs_percentual": 0.1, "percentual_extincao_tributos_antigos": 0.0, "valor_estimado_tributo": 427500.0}
        ],
        memoria_calculo=[
            {"passo": 1, "titulo": "Base de Cálculo", "fundamento_legal": "Art. 156-A", "formula": "Faturamento", "memoria_calculo": "3.000.000", "subtotal": "R$ 3.000.000,00"}
        ],
        homologado_por="Contador Responsável",
        homologado_em=datetime.now()
    )
    db.add(snapshot)
    db.commit()

    res = client.get(f"/reforma-tributaria/simulacao/{snapshot.id}/pdf")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert "inline; filename=" in res.headers["content-disposition"]
    assert res.content.startswith(b"%PDF")


def test_delete_simulacao_nao_homologada_sucesso(client, db, ambiente_reforma):
    """Garante que pareceres não homologados podem ser excluídos com sucesso pelo admin."""
    admin = ambiente_reforma["admin"]
    cliente = ambiente_reforma["cliente"]

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    # Criar parecer em rascunho (não homologado)
    snap = SimulacaoReforma(
        tenant_id=admin.tenant_id,
        cliente_id=cliente.id,
        versao=1,
        titulo="Diagnóstico Provisório Rascunho",
        regime_apurado="LUCRO PRESUMIDO",
        cenario_aplicado="BASE",
        dados_entrada_snapshot={"faturamento": 100000.0},
        resultado_consolidado={"carga_atual_anual": 10000.0},
        cronograma_transicao=[],
        memoria_calculo=[],
        status_aprovacao="RASCUNHO",
        homologado_por=None,
        homologado_em=None
    )
    db.add(snap)
    db.commit()
    snap_id = snap.id

    # Excluir via endpoint
    res = client.delete(f"/reforma-tributaria/simulacao/{snap_id}")
    assert res.status_code == 200
    assert res.json()["status"] == "SUCESSO"

    # Verificar que foi removido do banco
    db.expire_all()
    buscado = db.query(SimulacaoReforma).filter(SimulacaoReforma.id == snap_id).first()
    assert buscado is None


def test_delete_simulacao_homologada_bloqueada(client, db, ambiente_reforma):
    """Garante que pareceres já homologados NÃO podem ser excluídos, preservando a validade jurídica."""
    admin = ambiente_reforma["admin"]
    cliente = ambiente_reforma["cliente"]

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    # Criar parecer já homologado
    snap = SimulacaoReforma(
        tenant_id=admin.tenant_id,
        cliente_id=cliente.id,
        versao=2,
        titulo="Diagnóstico Oficial Certificado",
        regime_apurado="LUCRO REAL",
        cenario_aplicado="BASE",
        dados_entrada_snapshot={"faturamento": 5000000.0},
        resultado_consolidado={"carga_atual_anual": 500000.0},
        cronograma_transicao=[],
        memoria_calculo=[],
        status_aprovacao="HOMOLOGADO_ADMIN",
        homologado_por="Contador Responsável",
        homologado_em=datetime.now()
    )
    db.add(snap)
    db.commit()
    snap_id = snap.id

    # Tentar excluir via endpoint
    res = client.delete(f"/reforma-tributaria/simulacao/{snap_id}")
    assert res.status_code == 400
    assert "homologados" in res.json()["detail"].lower()

    # Verificar que permaneceu intacto no banco
    db.expire_all()
    buscado = db.query(SimulacaoReforma).filter(SimulacaoReforma.id == snap_id).first()
    assert buscado is not None


def test_delete_simulacao_inexistente_retorna_404(client, db, ambiente_reforma):
    """Garante que tentar excluir ID inexistente retorna 404."""
    admin = ambiente_reforma["admin"]

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    fake_id = uuid.uuid4()
    res = client.delete(f"/reforma-tributaria/simulacao/{fake_id}")
    assert res.status_code == 404


def test_delete_simulacao_usuario_sem_permissao_retorna_403(client, db, ambiente_reforma):
    """Garante que usuários que não são ADMIN/MASTER não podem excluir pareceres."""
    tenant = ambiente_reforma["tenant"]
    cliente = ambiente_reforma["cliente"]

    usuario_comum = Usuario(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        nome="Assistente",
        email=f"assistente_{uuid.uuid4().hex[:6]}@escritorio.com",
        nivel="USER",
        ativo=True
    )
    db.add(usuario_comum)

    snap = SimulacaoReforma(
        tenant_id=tenant.id,
        cliente_id=cliente.id,
        versao=1,
        titulo="Diagnóstico Qualquer",
        regime_apurado="SIMPLES",
        cenario_aplicado="BASE",
        dados_entrada_snapshot={},
        resultado_consolidado={},
        cronograma_transicao=[],
        memoria_calculo=[],
        homologado_por=None
    )
    db.add(snap)
    db.commit()

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: usuario_comum

    res = client.delete(f"/reforma-tributaria/simulacao/{snap.id}")
    assert res.status_code == 403


def test_render_tabela_historico_exibe_botao_excluir_somente_quando_nao_homologado(client, db, ambiente_reforma):
    """Garante que a UI renderiza o botão de excluir somente para pareceres não homologados."""
    admin = ambiente_reforma["admin"]
    cliente = ambiente_reforma["cliente"]

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    # 1. Parecer não homologado
    snap_nao_homologado = SimulacaoReforma(
        tenant_id=admin.tenant_id,
        cliente_id=cliente.id,
        versao=1,
        titulo="Parecer Rascunho Teste",
        regime_apurado="LUCRO PRESUMIDO",
        cenario_aplicado="BASE",
        dados_entrada_snapshot={},
        resultado_consolidado={},
        cronograma_transicao=[],
        memoria_calculo=[],
        homologado_por=None
    )
    # 2. Parecer homologado
    snap_homologado = SimulacaoReforma(
        tenant_id=admin.tenant_id,
        cliente_id=cliente.id,
        versao=2,
        titulo="Parecer Homologado Teste",
        regime_apurado="LUCRO PRESUMIDO",
        cenario_aplicado="BASE",
        dados_entrada_snapshot={},
        resultado_consolidado={},
        cronograma_transicao=[],
        memoria_calculo=[],
        homologado_por="Contador Responsável",
        homologado_em=datetime.now()
    )
    db.add_all([snap_nao_homologado, snap_homologado])
    db.commit()

    res = client.get("/reforma-tributaria")
    assert res.status_code == 200
    html = res.text

    # O botão com onclick excluirParecer para o não homologado deve estar presente
    assert f"excluirParecer('{snap_nao_homologado.id}'" in html
    # O botão com onclick excluirParecer para o homologado NÃO deve estar presente
    assert f"excluirParecer('{snap_homologado.id}'" not in html


def test_download_pdf_parecer_homologado_e_rascunho(client, db, ambiente_reforma):
    """Garante que a geração de PDF funciona tanto para parecer homologado quanto rascunho."""
    admin = ambiente_reforma["admin"]
    cliente = ambiente_reforma["cliente"]

    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    snap_homologado = SimulacaoReforma(
        tenant_id=admin.tenant_id,
        cliente_id=cliente.id,
        versao=1,
        titulo="Parecer Homologado PDF Teste",
        regime_apurado="LUCRO PRESUMIDO",
        cenario_aplicado="BASE",
        dados_entrada_snapshot={"cnae": "6920-6/01", "setor": "SERVICOS"},
        resultado_consolidado={"origem_b2b": "ESTIMADO_SEM_A10"},
        cronograma_transicao=[],
        memoria_calculo=[],
        homologado_por="Dr. Auditor Técnico / CRC 123456",
        homologado_em=datetime.now()
    )
    snap_rascunho = SimulacaoReforma(
        tenant_id=admin.tenant_id,
        cliente_id=cliente.id,
        versao=2,
        titulo="Parecer Rascunho PDF Teste",
        regime_apurado="SIMPLES NACIONAL",
        cenario_aplicado="BASE",
        dados_entrada_snapshot={"cnae": "4711-3/01", "setor": "COMERCIO"},
        resultado_consolidado={"origem_b2b": "ESTIMADO_SEM_A10"},
        cronograma_transicao=[],
        memoria_calculo=[],
        homologado_por=None,
        homologado_em=None
    )
    db.add_all([snap_homologado, snap_rascunho])
    db.commit()

    # 1. Download do homologado (sem linha de assinatura)
    res_h = client.get(f"/reforma-tributaria/simulacao/{snap_homologado.id}/pdf")
    assert res_h.status_code == 200
    assert res_h.headers["content-type"] == "application/pdf"
    assert len(res_h.content) > 1000

    # 2. Download do rascunho (com linha de assinatura)
    res_r = client.get(f"/reforma-tributaria/simulacao/{snap_rascunho.id}/pdf")
    assert res_r.status_code == 200
    assert res_r.headers["content-type"] == "application/pdf"
    assert len(res_r.content) > 1000



