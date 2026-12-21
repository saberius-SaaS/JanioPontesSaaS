"""
Testes unitários da Auditoria de ICMS-ST por Produto (Entrada × Saída em janela de 6 meses).
100% síncronos, zero chamadas HTTP/Sybase reais.
"""
import uuid
from unittest.mock import MagicMock

from agent_dominio.queries_catalog import QUERIES_CATALOG, get_query_spec
from agent_dominio.sync_runner import DominioSyncRunner
from app.models.cliente import Cliente
from app.models.dominio import (
    DominioAgente,
    DominioAuditAchado,
    DominioEmpresaVinculo,
    DominioFiscalProdutoST,
)
from app.models.tenant import Tenant
from app.schemas.dominio import ALLOWED_COMMANDS, ALLOWED_QUERY_IDS, IngestRequest
from app.services.dominio import executar_auditoria_preventiva, ingerir_lote
from app.services.dominio.audit_rules_st import competencias_janela_retroativa


def _setup_empresa(db, *, codi_emp: int = 701, regime: str = "SIMPLES NACIONAL"):
    tenant = Tenant(razao_social="Tenant ST", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    cliente = Cliente(
        tenant_id=tenant.id,
        cliente="Comércio ST LTDA",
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


def test_contrato_q13_e_catalogo_agente():
    assert "Q13_FISCAL_PRODUTOS_ST" in ALLOWED_QUERY_IDS
    assert "CARGA_ENTRADA_ST_6M" in ALLOWED_COMMANDS
    assert "Q13_FISCAL_PRODUTOS_ST" in QUERIES_CATALOG
    assert "Q13B_FISCAL_ENTRADAS_PRODUTOS_ST" in QUERIES_CATALOG
    spec = get_query_spec("Q13_FISCAL_PRODUTOS_ST")
    assert "efmvspro" in spec.sql and "efmvepro" in spec.sql


def test_janela_retroativa_6_meses():
    assert competencias_janela_retroativa("03/2026", meses=6) == [
        "03/2026",
        "02/2026",
        "01/2026",
        "12/2025",
        "11/2025",
        "10/2025",
    ]


def test_auditoria_st_produto_simples_com_entrada_st_retroativa(db):
    tenant, cliente, _, agente = _setup_empresa(db, codi_emp=701, regime="SIMPLES NACIONAL")

    # Entrada ST 4 meses antes (08/2026) e saída ST em 12/2026 -> Válido
    ingerir_lote(
        db,
        agente,
        IngestRequest(
            batch_uuid=uuid.uuid4(),
            query_id="Q13_FISCAL_PRODUTOS_ST",
            competencia="08/2026",
            records=[
                {
                    "codi_emp": 701,
                    "tipo_op": "ENTRADA",
                    "codigo_produto": "P001",
                    "descricao_produto": "REFRIGERANTE 2L",
                    "ncm": "22021000",
                    "cfop": "1403",
                    "cst": "060",
                    "qtd_docs": 2,
                    "valor_contabil": 1000.0,
                }
            ],
        ),
    )
    ingerir_lote(
        db,
        agente,
        IngestRequest(
            batch_uuid=uuid.uuid4(),
            query_id="Q13_FISCAL_PRODUTOS_ST",
            competencia="12/2026",
            records=[
                {
                    "codi_emp": 701,
                    "tipo_op": "SAIDA",
                    "codigo_produto": "P001",
                    "descricao_produto": "REFRIGERANTE 2L",
                    "ncm": "22021000",
                    "cfop": "5405",
                    "cst": "500",
                    "qtd_docs": 5,
                    "valor_contabil": 1500.0,
                }
            ],
        ),
    )

    res = executar_auditoria_preventiva(db, tenant_id=tenant.id, cliente_id=cliente.id, competencia="12/2026")
    achados = db.query(DominioAuditAchado).filter_by(
        cliente_id=cliente.id, competencia="12/2026", regra_codigo="PROD_ICMS_ST_SEM_ENTRADA_ST"
    ).all()
    assert res["achados_abertos"] == 0
    assert len(achados) == 0


def test_auditoria_st_produto_lucro_presumido_divergente_e_sem_historico(db):
    tenant, cliente, _, agente = _setup_empresa(db, codi_emp=702, regime="LUCRO PRESUMIDO")

    # P002 entrou tributado normal (CST 000 / CFOP 1102)
    ingerir_lote(
        db,
        agente,
        IngestRequest(
            batch_uuid=uuid.uuid4(),
            query_id="Q13_FISCAL_PRODUTOS_ST",
            competencia="11/2026",
            records=[
                {
                    "codi_emp": 702,
                    "tipo_op": "ENTRADA",
                    "codigo_produto": "P002",
                    "descricao_produto": "PARAFUSO ACO",
                    "ncm": "73181500",
                    "cfop": "1102",
                    "cst": "000",
                    "qtd_docs": 1,
                    "valor_contabil": 500.0,
                }
            ],
        ),
    )
    # P004 entrou há 7 meses (fora da janela de 6 meses para 12/2026)
    db.add(
        DominioFiscalProdutoST(
            tenant_id=tenant.id,
            cliente_id=cliente.id,
            codi_emp=702,
            competencia="05/2026",
            tipo_op="ENTRADA",
            codigo_produto="P004",
            descricao_produto="ITEM ANTIGO",
            cfop="1403",
            cst_csosn="060",
            valor_contabil=200.0,
        )
    )
    db.commit()

    # Saídas em 12/2026: P002 (entrada normal), P003 (sem histórico), P004 (entrada fora dos 6m)
    ingerir_lote(
        db,
        agente,
        IngestRequest(
            batch_uuid=uuid.uuid4(),
            query_id="Q13_FISCAL_PRODUTOS_ST",
            competencia="12/2026",
            records=[
                {
                    "codi_emp": 702,
                    "tipo_op": "SAIDA",
                    "codigo_produto": "P002",
                    "descricao_produto": "PARAFUSO ACO",
                    "cfop": "5405",
                    "cst": "060",
                    "qtd_docs": 3,
                    "valor_contabil": 1000.0,
                },
                {
                    "codi_emp": 702,
                    "tipo_op": "SAIDA",
                    "codigo_produto": "P003",
                    "descricao_produto": "ITEM SEM COMPRA",
                    "cfop": "6404",
                    "cst": "060",
                    "qtd_docs": 1,
                    "valor_contabil": 500.0,
                },
                {
                    "codi_emp": 702,
                    "tipo_op": "SAIDA",
                    "codigo_produto": "P004",
                    "descricao_produto": "ITEM ANTIGO",
                    "cfop": "5405",
                    "cst": "060",
                    "qtd_docs": 1,
                    "valor_contabil": 500.0,
                },
            ],
        ),
    )

    executar_auditoria_preventiva(db, tenant_id=tenant.id, cliente_id=cliente.id, competencia="12/2026")
    achado = db.query(DominioAuditAchado).filter_by(
        cliente_id=cliente.id, competencia="12/2026", regra_codigo="PROD_ICMS_ST_SEM_ENTRADA_ST"
    ).first()
    assert achado is not None
    assert achado.severidade == "CRITICO"
    assert float(achado.impacto_financeiro_estimado) == 360.0  # 18% de (1000 + 500 + 500)
    motivos = {ev["codigo_produto"]: ev["motivo"] for ev in achado.evidencia_docs_json}
    assert motivos["P002"] == "ENTRADA_TRIBUTADA_NORMAL"
    assert motivos["P003"] == "SEM_HISTORICO_ENTRADA_6M"
    assert motivos["P004"] == "SEM_HISTORICO_ENTRADA_6M"


def test_agent_carga_entrada_st_6m_mocked():
    reader = MagicMock()
    reader.execute_query.return_value = ([{"codi_emp": 701, "codigo_produto": "P001", "cfop": "1403", "cst": "060"}], 12)
    spooler = MagicMock()
    client = MagicMock()
    guard = MagicMock()
    guard.is_circuit_open.return_value = False
    guard.is_heavy_window_open.return_value = True

    runner = DominioSyncRunner(reader=reader, spooler=spooler, client=client, safety_guard=guard)
    res = runner._run_carga_entrada_st_6m({"competencia": "12/2026", "codi_emp": 701})
    assert res["meses"] == 6
    assert res["registros"] == 6
    assert spooler.enqueue_batch.call_count == 6


def test_ingestao_q13_multiplos_lotes_preserva_todos_itens(db):
    tenant, cliente, _, agente = _setup_empresa(db, codi_emp=703, regime="LUCRO PRESUMIDO")

    ingerir_lote(
        db,
        agente,
        IngestRequest(
            batch_uuid=uuid.uuid4(),
            query_id="Q13_FISCAL_PRODUTOS_ST",
            competencia="12/2026",
            records=[
                {
                    "codi_emp": 703,
                    "tipo_op": "ENTRADA",
                    "codigo_produto": "P100",
                    "cfop": "1403",
                    "cst": "060",
                    "valor_contabil": 100.0,
                }
            ],
        ),
    )
    ingerir_lote(
        db,
        agente,
        IngestRequest(
            batch_uuid=uuid.uuid4(),
            query_id="Q13_FISCAL_PRODUTOS_ST",
            competencia="12/2026",
            records=[
                {
                    "codi_emp": 703,
                    "tipo_op": "ENTRADA",
                    "codigo_produto": "P200",
                    "cfop": "1403",
                    "cst": "060",
                    "valor_contabil": 200.0,
                }
            ],
        ),
    )

    itens = db.query(DominioFiscalProdutoST).filter_by(
        tenant_id=tenant.id, cliente_id=cliente.id, competencia="12/2026", tipo_op="ENTRADA"
    ).all()
    codigos = {i.codigo_produto for i in itens}
    assert codigos == {"P100", "P200"}


def test_auditoria_st_sem_saidas_com_entradas_emite_atencao(db):
    tenant, cliente, _, agente = _setup_empresa(db, codi_emp=704, regime="SIMPLES NACIONAL")

    ingerir_lote(
        db,
        agente,
        IngestRequest(
            batch_uuid=uuid.uuid4(),
            query_id="Q13_FISCAL_PRODUTOS_ST",
            competencia="11/2026",
            records=[
                {
                    "codi_emp": 704,
                    "tipo_op": "ENTRADA",
                    "codigo_produto": "P300",
                    "cfop": "1403",
                    "cst": "060",
                    "valor_contabil": 300.0,
                }
            ],
        ),
    )

    res = executar_auditoria_preventiva(db, tenant_id=tenant.id, cliente_id=cliente.id, competencia="12/2026")
    achado = db.query(DominioAuditAchado).filter_by(
        cliente_id=cliente.id, competencia="12/2026", regra_codigo="PROD_ICMS_ST_BASE_SAIDA_AUSENTE"
    ).first()
    assert res["achados_abertos"] == 1
    assert achado is not None
    assert achado.severidade == "ATENCAO"
