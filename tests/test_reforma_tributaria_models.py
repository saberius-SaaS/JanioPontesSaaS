"""
Testes unitários dos modelos da Reforma Tributária (Fase 1: Fundação & Modelagem).
Garante conformidade com P0: isolamento total, zero network calls e execução < 500ms.
"""
import uuid
import pytest
from app.models.reforma_tributaria import ParametrosReforma, ClienteDossieReforma, SimulacaoReforma
from app.models.cliente import Cliente
from app.models.tenant import Tenant


def test_import_and_metadata_reforma_tributaria():
    """Verifica se os modelos estão devidamente mapeados na Base SQLAlchemy."""
    assert ParametrosReforma.__tablename__ == "parametros_reforma_tributaria"
    assert ClienteDossieReforma.__tablename__ == "clientes_dossies_reforma"
    assert SimulacaoReforma.__tablename__ == "simulacoes_reforma_tributaria"


def test_instanciacao_parametros_reforma(db):
    """Testa criação e valores padrão dos parâmetros legais da Reforma."""
    tenant_id = uuid.uuid4()
    # Criar tenant fake para integridade
    tenant = Tenant(id=tenant_id, razao_social="Escritório Teste")
    db.add(tenant)
    db.commit()

    params = ParametrosReforma(
        tenant_id=tenant_id,
        ano_vigencia=2026,
        atualizado_por="Admin Teste"
    )
    db.add(params)
    db.commit()
    db.refresh(params)

    assert params.id is not None
    assert float(params.aliquota_cbs) == 8.80
    assert float(params.aliquota_ibs) == 17.70
    assert float(params.aliquota_total_padrao) == 26.50
    assert float(params.reducao_saude_educacao) == 60.00
    assert float(params.reducao_profissoes_regulamentadas) == 30.00


def test_instanciacao_dossie_e_simulacao_reforma(db):
    """Testa criação do dossiê contínuo e de um snapshot de simulação vinculado ao cliente."""
    tenant_id = uuid.uuid4()
    tenant = Tenant(id=tenant_id, razao_social="Escritório Teste 2")
    db.add(tenant)
    
    cliente = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        cliente="Hospital e Maternidade Modelo LTDA",
        cnpj="12.345.678/0001-90",
        regime="LUCRO PRESUMIDO",
        status="ATIVO"
    )
    db.add(cliente)
    db.commit()

    # Criar Dossiê Permanente
    dossie = ClienteDossieReforma(
        tenant_id=tenant_id,
        cliente_id=cliente.id,
        regime_apurado="LUCRO PRESUMIDO",
        setor_atuacao="SAUDE",
        cnae_principal="8610-1/01",
        faturamento_anual_total=5000000.00,
        faturamento_servicos=5000000.00,
        percentual_b2b=30.00,
        percentual_b2c=70.00,
        compras_insumos_com_credito=1200000.00,
        despesas_folha_salarios=2200000.00,
        percentual_compras_simples=25.00,
        atualizado_por="Analista Fiscal"
    )
    db.add(dossie)
    db.commit()
    db.refresh(dossie)

    assert dossie.id is not None
    assert float(dossie.faturamento_anual_total) == 5000000.00
    assert float(dossie.despesas_folha_salarios) == 2200000.00

    # Criar Snapshot de Simulação Versionado
    simulacao = SimulacaoReforma(
        tenant_id=tenant_id,
        cliente_id=cliente.id,
        dossie_id=dossie.id,
        versao=1,
        titulo="Diagnóstico Inicial 2026-2033 - Saúde",
        regime_apurado="LUCRO PRESUMIDO",
        cenario_aplicado="BASE",
        dados_entrada_snapshot={"faturamento": 5000000.00, "setor": "SAUDE"},
        resultado_consolidado={"imposto_atual": 432500.00, "imposto_futuro": 402800.00},
        cronograma_transicao={"2026": 12000.00, "2033": 402800.00},
        memoria_calculo={"artigo": "Art. 8º da EC 132/2023", "aliquota_efetiva": "10.6%"},
        status_aprovacao="RASCUNHO",
        criado_por="Analista Fiscal"
    )
    db.add(simulacao)
    db.commit()
    db.refresh(simulacao)

    assert simulacao.id is not None
    assert simulacao.versao == 1
    assert simulacao.status_aprovacao == "RASCUNHO"
    assert simulacao.liberado_portal_cliente is False
    assert cliente.dossie_reforma.id == dossie.id
    assert len(cliente.simulacoes_reforma) == 1
