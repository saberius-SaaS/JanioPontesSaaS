"""
Testes unitários e de integração do Marco 5:
- Queries Q10, Q11, Q12 (canceladas/denegadas, retenções serviços, saldo credor anterior ICMS)
- Matriz de Auditoria por Declaração Crítica (DAPI/SPED, DCTFWeb/Reinf/DP, EFD-Contrib/MIT, PGDAS, ECD/ECF)
- Inteligência Contínua (CFO Virtual, Reforma Tributária, Planejamento Tributário e Alertas de Oportunidade)
100% síncronos, zero chamadas HTTP/Sybase reais, < 0.50s por teste.
"""
from decimal import Decimal
import uuid

from app.models.balancete import BalanceteAnalise
from app.models.cliente import Cliente
from app.models.dominio import (
    DominioAgente,
    DominioApuracaoFiscal,
    DominioAuditAchado,
    DominioEmpresaVinculo,
    DominioFiscalDocumento,
    DominioFiscalResumoTributario,
)
from app.models.reforma_tributaria import ClienteDossieReforma
from app.models.tenant import Tenant
from app.schemas.dominio import ALLOWED_QUERY_IDS, IngestRequest
from app.services.dominio import (
    executar_auditoria_preventiva,
    executar_inteligencia_continua_lote,
    ingerir_lote,
    registrar_apuracoes_fiscais,
    registrar_contabil_saldos,
    registrar_fiscal_resumo,
    registrar_folha_resumo,
)
from agent_dominio.queries_catalog import QUERIES_CATALOG, get_query_spec


def _setup_cliente_vinculo(db, *, codi_emp: int = 505, regime: str = "LUCRO PRESUMIDO"):
    tenant = Tenant(razao_social="Marco5 Tenant", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    cliente = Cliente(
        tenant_id=tenant.id,
        cliente="Empresa Marco5 LTDA",
        cnpj=f"{uuid.uuid4().int % 10**14:014d}",
        status="ATIVO",
        regime=regime,
    )
    db.add(cliente)
    db.flush()

    vinculo = DominioEmpresaVinculo(
        tenant_id=tenant.id,
        cliente_id=cliente.id,
        codi_emp=codi_emp,
        cnpj=cliente.cnpj,
    )
    db.add(vinculo)
    agente = DominioAgente(
        tenant_id=tenant.id,
        nome=f"agente-{codi_emp}",
        status="ONLINE",
    )
    db.add(agente)
    db.commit()
    return tenant, cliente, vinculo, agente


def test_queries_catalog_marco5_q10_q11_q12():
    for qid in (
        "Q10_FISCAL_CANCELADAS_DENEGADAS",
        "Q11_FISCAL_SERVICOS_RETENCOES",
        "Q12_ICMS_SALDO_CREDOR_ANTERIOR",
    ):
        assert qid in QUERIES_CATALOG
        assert qid in ALLOWED_QUERY_IDS
        spec = get_query_spec(qid)
        sql_upper = spec.sql.upper()
        assert sql_upper.startswith("SELECT ")
        for forbidden in ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "ALTER "):
            assert forbidden not in sql_upper


def test_ingestao_q10_q11_q12_via_ingerir_lote(db):
    tenant, cliente, _, agente = _setup_cliente_vinculo(db, codi_emp=501)

    lote_q10, rep10 = ingerir_lote(
        db,
        agente,
        IngestRequest(
            batch_uuid=uuid.uuid4(),
            query_id="Q10_FISCAL_CANCELADAS_DENEGADAS",
            competencia="12/2026",
            records=[
                {
                    "codi_emp": 501,
                    "codi_doc": 9901,
                    "tipo_op": "SAIDA",
                    "numero_nf": "1234",
                    "cancelada": "S",
                    "valor_contabil": 2500.00,
                }
            ],
        ),
    )
    assert rep10 is False
    assert lote_q10.status == "PROCESSADO"

    lote_q11, _ = ingerir_lote(
        db,
        agente,
        IngestRequest(
            batch_uuid=uuid.uuid4(),
            query_id="Q11_FISCAL_SERVICOS_RETENCOES",
            competencia="12/2026",
            records=[
                {
                    "codi_emp": 501,
                    "cfop": "1933",
                    "qtd_docs": 3,
                    "valor_contabil": 15000.00,
                    "base_retencao": 15000.00,
                    "retencoes": 922.50,
                }
            ],
        ),
    )
    assert lote_q11.status == "PROCESSADO"

    lote_q12, _ = ingerir_lote(
        db,
        agente,
        IngestRequest(
            batch_uuid=uuid.uuid4(),
            query_id="Q12_ICMS_SALDO_CREDOR_ANTERIOR",
            competencia="12/2026",
            records=[{"codi_emp": 501, "valor_apurado": 400.00, "competencia_ref": "2026-11-01"}],
        ),
    )
    assert lote_q12.status == "PROCESSADO"

    docs = db.query(DominioFiscalDocumento).filter_by(tenant_id=tenant.id, cliente_id=cliente.id).all()
    assert len(docs) == 1 and docs[0].cancelada == "S"
    resumos = db.query(DominioFiscalResumoTributario).filter_by(tenant_id=tenant.id, tipo_op="SERVICO_RETENCAO").all()
    assert len(resumos) == 1 and float(resumos[0].retencoes) == 922.50
    apurs = db.query(DominioApuracaoFiscal).filter_by(tenant_id=tenant.id, tributo="ICMS_SALDO_CREDOR_ANT").all()
    assert len(apurs) == 1 and float(apurs[0].valor_apurado) == 400.00


def test_matriz_declaracoes_sped_dapi_reinf_ecd_shadow_mode(db):
    tenant, cliente, _, _ = _setup_cliente_vinculo(db, codi_emp=502, regime="LUCRO PRESUMIDO")

    registrar_fiscal_resumo(
        db,
        tenant.id,
        "12/2026",
        [
            {
                "codi_emp": 502,
                "tipo_op": "ENTRADA",
                "cfop": "1556",
                "cst_csosn": "50",
                "valor_contabil": 2000.00,
                "valor_icms": 360.00,
                "valor_pis": 33.00,
                "valor_cofins": 152.00,
            },
            {
                "codi_emp": 502,
                "tipo_op": "SAIDA",
                "cfop": "5102",
                "cst_csosn": "00",
                "valor_contabil": 10000.00,
                "valor_icms": 1800.00,
            },
            {
                "codi_emp": 502,
                "tipo_op": "SERVICO_RETENCAO",
                "cfop": "1933",
                "valor_contabil": 5000.00,
                "retencoes": 307.50,
            },
        ],
    )
    registrar_apuracoes_fiscais(
        db,
        tenant.id,
        "12/2026",
        [
            {"codi_emp": 502, "tributo": "ICMS", "valor_apurado": 2500.00},
            {"codi_emp": 502, "tributo": "INSS", "valor_apurado": 1200.00},
        ],
    )
    registrar_folha_resumo(
        db,
        tenant.id,
        "12/2026",
        [
            {
                "codi_emp": 502,
                "qtd_ativos": 4,
                "qtd_admissoes": 1,
                "total_proventos": 8000.00,
                "valor_inss": 900.00,
            }
        ],
    )
    registrar_contabil_saldos(
        db,
        tenant.id,
        "12/2026",
        [
            {
                "codi_emp": 502,
                "codigo_conta": "1.1.1.01",
                "classificacao": "1.1.1.01",
                "nome_conta": "Caixa Geral",
                "saldo_atual": -150.00,
            },
            {
                "codi_emp": 502,
                "codigo_conta": "1.1.9.99",
                "classificacao": "1.1.9.99",
                "nome_conta": "Conta Transitória Folha",
                "saldo_atual": 500.00,
            },
        ],
    )
    db.commit()

    res = executar_auditoria_preventiva(
        db,
        tenant_id=tenant.id,
        cliente_id=cliente.id,
        competencia="12/2026",
        criar_tarefas_auditar=False,
    )
    assert res["shadow_mode"] is True
    assert res["tarefas_criadas"] == 0

    codigos = {
        a.regra_codigo
        for a in db.query(DominioAuditAchado).filter_by(tenant_id=tenant.id, cliente_id=cliente.id).all()
    }
    assert "DECL_SPED_CREDITO_INDEVIDO" in codigos
    assert "DECL_DAPI_BATIMENTO_ICMS" in codigos
    assert "DECL_REINF_RETENCAO_SEM_OBRIGACAO" in codigos
    assert "DECL_DCTFWEB_BATIMENTO_INSS" in codigos
    assert "DECL_DP_EVENTO_SEM_TAREFA" in codigos
    assert "DECL_EFD_CONTRIB_CREDITO_VEDADO" in codigos
    assert "DECL_ECD_CAIXA_CREDOR" in codigos
    assert "DECL_ECD_TRANSITORIA_NAO_ZERADA" in codigos


def test_inteligencia_continua_lote_e_oportunidade_tributaria(db):
    tenant, cliente, _, _ = _setup_cliente_vinculo(db, codi_emp=503, regime="LUCRO PRESUMIDO")

    registrar_fiscal_resumo(
        db,
        tenant.id,
        "12/2026",
        [
            {
                "codi_emp": 503,
                "tipo_op": "SAIDA",
                "cfop": "5102",
                "cst_csosn": "00",
                "valor_contabil": 40000.00,
            }
        ],
    )
    registrar_contabil_saldos(
        db,
        tenant.id,
        "12/2026",
        [
            {
                "codi_emp": 503,
                "codigo_conta": "3.1.1.01",
                "classificacao": "3.1.1.01",
                "nome_conta": "Receita Bruta de Vendas",
                "debitos": 0.0,
                "creditos": 40000.00,
                "saldo_atual": 40000.00,
            }
        ],
    )
    registrar_folha_resumo(
        db,
        tenant.id,
        "12/2026",
        [{"codi_emp": 503, "qtd_ativos": 2, "total_proventos": 6000.00}],
    )
    db.commit()

    res = executar_inteligencia_continua_lote(
        db,
        tenant_id=tenant.id,
        competencia="12/2026",
        usuario_email="admin@jp.com",
    )
    assert res["empresas_processadas"] == 1
    assert res["empresas_ignoradas_criticas"] == 0
    assert res["oportunidades_identificadas"] >= 0

    bal = db.query(BalanceteAnalise).filter_by(tenant_id=tenant.id, cliente_id=cliente.id, mes_ano="12/2026").first()
    assert bal is not None and Decimal(str(bal.receita_bruta)) == Decimal("40000.00")

    dossie = db.query(ClienteDossieReforma).filter_by(tenant_id=tenant.id, cliente_id=cliente.id).first()
    assert dossie is not None and Decimal(str(dossie.faturamento_anual_total)) == Decimal("480000.00")
