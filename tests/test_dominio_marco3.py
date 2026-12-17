"""
Testes unitários e de integração do Marco 3 (Auditoria Preventiva, CFO/Reforma e PDF).
100% síncronos, zero chamadas HTTP/Sybase reais, < 0.50s por teste.
"""
from datetime import datetime, timedelta
from decimal import Decimal
import uuid

import pytest

from app.core.timezone import BRT
from app.models.balancete import BalanceteAnalise
from app.models.cliente import Cliente
from app.models.dominio import DominioAuditAchado, DominioEmpresaVinculo
from app.models.reforma_tributaria import ClienteDossieReforma
from app.models.tarefa import Tarefa
from app.models.tenant import Tenant
from app.services.dominio import (
    alimentar_cfo_e_reforma_por_dominio,
    executar_auditoria_preventiva,
    fora_da_janela_estabilizacao,
    gerar_relatorio_auditoria_pdf,
    registrar_contabil_saldos,
    registrar_fiscal_resumo,
    registrar_folha_resumo,
    silenciar_achado,
)


def test_settle_window_15_minutos():
    agora = datetime(2026, 12, 11, 14, 30, tzinfo=BRT)
    assert fora_da_janela_estabilizacao(agora - timedelta(minutes=5), now_br=agora) is False
    assert fora_da_janela_estabilizacao(agora - timedelta(minutes=20), now_br=agora) is True


def test_auditoria_simples_cruzada_auto_resolucao_e_silenciamento(db):
    tenant = Tenant(razao_social="Marco3 Audit", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    cliente = Cliente(
        tenant_id=tenant.id,
        cliente="Farmacia Simples LTDA",
        cnpj="44444444000144",
        status="ATIVO",
        regime="SIMPLES",
    )
    db.add(cliente)
    db.flush()

    vinculo = DominioEmpresaVinculo(
        tenant_id=tenant.id,
        cliente_id=cliente.id,
        codi_emp=404,
        cnpj="44444444000144",
    )
    db.add(vinculo)
    db.commit()

    # Ingestão Q04 com NCM monofásico tributado + CFOP 5405 com ICMS destacado
    registrar_fiscal_resumo(
        db,
        tenant.id,
        "12/2026",
        [
            {
                "codi_emp": 404,
                "tipo_op": "SAIDA",
                "cfop": "5405",
                "cst_csosn": "500",
                "ncm": "30049099",
                "valor_contabil": 10000.00,
                "valor_pis": 65.00,
                "valor_cofins": 300.00,
                "valor_icms": 180.00,
            }
        ],
    )
    # Ingestão Q06 com receita contábil divergente da fiscal
    registrar_contabil_saldos(
        db,
        tenant.id,
        "12/2026",
        [
            {
                "codi_emp": 404,
                "codigo_conta": "31101",
                "classificacao": "3.1.1.01",
                "nome_conta": "Receita Bruta de Vendas",
                "creditos": 8500.00,
                "debitos": 0.0,
            }
        ],
    )
    db.commit()

    # Execução em Shadow Mode (não cria tarefas na fila ativa)
    res = executar_auditoria_preventiva(
        db,
        tenant_id=tenant.id,
        cliente_id=cliente.id,
        competencia="12/2026",
        criar_tarefas_auditar=False,
        folha_12m=Decimal("27000.00"),
        rbt12=Decimal("100000.00"),
    )
    assert res["shadow_mode"] is True
    assert res["tarefas_criadas"] == 0
    assert res["achados_abertos"] >= 4  # Monofásico, ICMS-ST, Fator R, Cruzado Receita, Cobertura

    assert db.query(Tarefa).filter_by(tenant_id=tenant.id, cliente_id=cliente.id).count() == 0

    # Silenciamento homologado
    silenciar_achado(
        db,
        tenant_id=tenant.id,
        cliente_id=cliente.id,
        regra_codigo="SN_ICMS_ST_SEM_SEGREGACAO",
        motivo="Operação interestadual homologada",
        aprovado_por="admin@janiopontes.com.br",
    )
    ach_st = (
        db.query(DominioAuditAchado)
        .filter_by(tenant_id=tenant.id, cliente_id=cliente.id, regra_codigo="SN_ICMS_ST_SEM_SEGREGACAO")
        .first()
    )
    assert ach_st.status == "SILENCIADO"

    # Corrige receita contábil -> deve auto-resolver CRUZ_RECEITA_FISCAL_CONTABIL
    registrar_contabil_saldos(
        db,
        tenant.id,
        "12/2026",
        [
            {
                "codi_emp": 404,
                "codigo_conta": "31101",
                "classificacao": "3.1.1.01",
                "nome_conta": "Receita Bruta de Vendas",
                "creditos": 10000.00,
                "debitos": 0.0,
            }
        ],
    )
    db.commit()

    res2 = executar_auditoria_preventiva(
        db,
        tenant_id=tenant.id,
        cliente_id=cliente.id,
        competencia="12/2026",
        criar_tarefas_auditar=False,
    )
    assert res2["resolvidos_auto"] >= 1


def test_integracao_cfo_reforma_e_relatorio_pdf(db, client):
    tenant = Tenant(razao_social="Marco3 CFO", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    cliente = Cliente(
        tenant_id=tenant.id,
        cliente="Industria Lucro Real",
        cnpj="55555555000155",
        status="ATIVO",
        regime="LUCRO REAL",
    )
    db.add(cliente)
    db.flush()

    db.add(
        DominioEmpresaVinculo(
            tenant_id=tenant.id,
            cliente_id=cliente.id,
            codi_emp=505,
            cnpj="55555555000155",
        )
    )
    db.commit()

    registrar_fiscal_resumo(
        db,
        tenant.id,
        "12/2026",
        [
            {
                "codi_emp": 505,
                "tipo_op": "SAIDA",
                "cfop": "5102",
                "cst_csosn": "40",
                "valor_contabil": 50000.00,
            }
        ],
    )
    registrar_contabil_saldos(
        db,
        tenant.id,
        "12/2026",
        [
            {
                "codi_emp": 505,
                "codigo_conta": "11101",
                "classificacao": "1.1.1.01",
                "nome_conta": "Caixa Geral",
                "saldo_atual": 12000.00,
            },
            {
                "codi_emp": 505,
                "codigo_conta": "31101",
                "classificacao": "3.1.1.01",
                "nome_conta": "Receita Bruta",
                "creditos": 50000.00,
                "debitos": 0.0,
            },
        ],
    )
    registrar_folha_resumo(
        db,
        tenant.id,
        "12/2026",
        [{"codi_emp": 505, "qtd_ativos": 10, "total_proventos": 18000.00}],
    )
    db.commit()

    executar_auditoria_preventiva(
        db, tenant_id=tenant.id, cliente_id=cliente.id, competencia="12/2026"
    )

    out = alimentar_cfo_e_reforma_por_dominio(
        db,
        tenant_id=tenant.id,
        cliente_id=cliente.id,
        competencia="12/2026",
        usuario_email="admin@janiopontes.com.br",
    )
    assert out["receita_bruta_mes"] == 50000.00
    assert out["despesas_pessoal_mes"] == 18000.00
    assert out["saldo_caixa"] == 12000.00

    bal = db.query(BalanceteAnalise).filter_by(tenant_id=tenant.id, cliente_id=cliente.id, mes_ano="12/2026").first()
    dossie = db.query(ClienteDossieReforma).filter_by(tenant_id=tenant.id, cliente_id=cliente.id).first()
    assert bal is not None and float(bal.receita_bruta) == 50000.00
    assert dossie is not None and float(dossie.faturamento_anual_total) == 600000.00

    pytest.importorskip("reportlab", reason="reportlab não instalado no ambiente local")
    pdf_bytes = gerar_relatorio_auditoria_pdf(db, tenant_id=tenant.id, competencia="12/2026")
    assert pdf_bytes.startswith(b"%PDF")


def test_q09_documentos_enriquecimento_e_pdf_por_departamento(db):
    from agent_dominio.queries_catalog import get_query_spec
    from app.models.dominio import DominioAuditAchado, DominioFiscalDocumento
    from app.services.dominio.analytical_ingestion_service import registrar_fiscal_documentos
    from app.services.dominio.audit_engine import inferir_departamento_regra

    spec_q09 = get_query_spec("Q09_FISCAL_DOCS_AUDITORIA")
    assert "efsaidas" in spec_q09.sql and "chave_nfe_sai" in spec_q09.sql

    assert inferir_departamento_regra("LP_LR_CFOP_CST_INCOERENTE") == "FISCAL"
    assert inferir_departamento_regra("CRUZ_RECEITA_FISCAL_CONTABIL") == "CONTABIL"
    assert inferir_departamento_regra("SN_FATOR_R_ALERTA") == "TRABALHISTA"

    tenant = Tenant(razao_social="Marco3 Q09 Docs", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    cliente = Cliente(
        tenant_id=tenant.id,
        cliente="Empresa Lucro Presumido Q09 LTDA",
        cnpj="77777777000177",
        status="ATIVO",
        regime="LUCRO PRESUMIDO",
    )
    db.add(cliente)
    db.flush()

    db.add(
        DominioEmpresaVinculo(
            tenant_id=tenant.id,
            cliente_id=cliente.id,
            codi_emp=300,
            cnpj="77777777000177",
        )
    )
    db.commit()

    gravados = registrar_fiscal_documentos(
        db,
        tenant.id,
        "11/2026",
        [
            {
                "codi_emp": 300,
                "codi_sai": 9001,
                "tipo_op": "SAIDA",
                "numero_nf": "12345",
                "serie": "1",
                "modelo_doc": "55",
                "data_emissao": "2026-11-10",
                "chave_nfe": "31261112345678000190550010000123451000000010",
                "cancelada": "N",
                "cnpj_participante": "98765432000110",
                "nome_participante": "CLIENTE EXEMPLO LTDA",
                "uf": "MG",
                "cfop": "5102",
                "cst": "40",
                "ncm": "84713019",
                "valor_contabil": 1553.61,
                "base_calculo": 0.0,
                "valor_icms": 0.0,
            }
        ],
    )
    assert gravados == 1
    db.commit()
    assert db.query(DominioFiscalDocumento).filter_by(tenant_id=tenant.id, competencia="11/2026").count() == 1

    registrar_fiscal_resumo(
        db,
        tenant.id,
        "11/2026",
        [
            {
                "codi_emp": 300,
                "tipo_op": "SAIDA",
                "cfop": "5102",
                "cst": "40",
                "ncm": "84713019",
                "qtd_docs": 1,
                "valor_contabil": 1553.61,
            }
        ],
    )
    db.commit()
    res = executar_auditoria_preventiva(
        db, tenant_id=tenant.id, cliente_id=cliente.id, competencia="11/2026", criar_tarefas_auditar=False
    )
    assert res["achados_abertos"] >= 1

    achado = (
        db.query(DominioAuditAchado)
        .filter_by(tenant_id=tenant.id, cliente_id=cliente.id, regra_codigo="LP_LR_CFOP_CST_INCOERENTE")
        .first()
    )
    assert achado is not None
    assert (achado.explicacao_tecnica_json or {}).get("departamento") == "FISCAL"
    docs_ev = (achado.evidencia_docs_json or [{}])[0].get("documentos") or []
    assert len(docs_ev) == 1
    assert docs_ev[0]["numero_nf"] == "12345"
    assert docs_ev[0]["chave_nfe"] == "31261112345678000190550010000123451000000010"

    pytest.importorskip("reportlab", reason="reportlab não instalado no ambiente local")
    pdf_fiscal = gerar_relatorio_auditoria_pdf(
        db, tenant_id=tenant.id, competencia="11/2026", departamento="FISCAL"
    )
    pdf_trab = gerar_relatorio_auditoria_pdf(
        db, tenant_id=tenant.id, competencia="11/2026", departamento="TRABALHISTA"
    )
    assert pdf_fiscal.startswith(b"%PDF")
    assert pdf_trab.startswith(b"%PDF")
    assert len(pdf_fiscal) > len(pdf_trab)


def test_pdf_exibe_numeros_docs_fiscais_na_tabela_resumo():
    from app.services.dominio.audit_report_pdf import _formatar_numeros_docs, _match_docs_para_linha

    docs_str = _formatar_numeros_docs(
        [
            {"numero_nf": "1001", "serie": "1"},
            {"numero_nf": "1002", "serie": "1"},
            {"numero_nf": "1001", "serie": "1"},
        ],
        qtd_docs=2,
    )
    assert docs_str == "1001/1, 1002/1"
    assert _formatar_numeros_docs([], qtd_docs=3) == "Pendente Q09 (3 doc(s))"
    assert _match_docs_para_linha({"cfop": "5102", "documentos": [{"numero_nf": "55"}]}, []) == [
        {"numero_nf": "55"}
    ]
