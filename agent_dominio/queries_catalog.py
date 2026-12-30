"""
Catálogo oficial versionado (allowlist) de consultas Read-Only no Sybase SQL Anywhere 17 (bethadba).
Proibido SQL dinâmico: apenas query_ids registrados neste módulo podem ser executados.
"""
from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class QuerySpec:
    query_id: str
    sql: str
    timeout_seconds: int = 15
    description: str = ""
    is_heavy: bool = False


QUERIES_CATALOG: Dict[str, QuerySpec] = {
    "Q01_CDC_AUDADOS_DELTAS": QuerySpec(
        query_id="Q01_CDC_AUDADOS_DELTAS",
        timeout_seconds=15,
        description="Sensor CDC incremental via bethadba.audados (10 tabelas centrais).",
        sql=(
            "SELECT TOP 500 sequencial, table_id, codi_emp, data_hora "
            "FROM bethadba.audados "
            "WHERE sequencial > ? "
            "AND table_id IN (1000, 2175, 2047, 2049, 2056, 2058, 2070, 3021, 2010, 2003) "
            "ORDER BY sequencial ASC"
        ),
    ),
    "Q01B_CDC_AUDADOS_MAX_SEQ": QuerySpec(
        query_id="Q01B_CDC_AUDADOS_MAX_SEQ",
        timeout_seconds=10,
        description="Bootstrap seguro de watermark: captura MAX(sequencial) atual de bethadba.audados.",
        sql="SELECT COALESCE(MAX(sequencial), 0) AS max_seq FROM bethadba.audados",
    ),
    "Q02_EMPRESAS_CADASTRO_REGIME": QuerySpec(
        query_id="Q02_EMPRESAS_CADASTRO_REGIME",
        timeout_seconds=15,
        description="Cadastro de empresas ativas/especiais, módulos e regime vigente.",
        sql=(
            "SELECT e.codi_emp, e.nome_emp, e.cgce_emp, e.stat_emp, "
            "e.uefi_emp AS uefi, e.ucta_emp AS ucta, e.ufol_emp AS ufol, "
            "CASE "
            "  WHEN ef.RFED_PAR = 1 THEN 'LUCRO REAL' "
            "  WHEN ef.RFED_PAR = 2 AND ef.SIMPLESN_MEI_PAR = 'S' THEN 'MEI' "
            "  WHEN ef.RFED_PAR = 2 THEN 'SIMPLES NACIONAL' "
            "  WHEN ef.RFED_PAR = 5 THEN 'LUCRO PRESUMIDO' "
            "  WHEN ef.RFED_PAR = 8 THEN 'PESSOA FISICA' "
            "  WHEN ef.RFED_PAR = 9 THEN 'ISENTO/IMUNE' "
            "  WHEN fo.SIMPLES_NACIONAL IN (2, 3, 5) THEN 'SIMPLES NACIONAL' "
            "  WHEN fo.REGIME_FEDERAL = 1 THEN 'LUCRO REAL' "
            "  WHEN fo.REGIME_FEDERAL = 2 THEN 'LUCRO PRESUMIDO' "
            "  ELSE COALESCE(CAST(ef.RFED_PAR AS VARCHAR(20)), CAST(fo.REGIME_FEDERAL AS VARCHAR(20))) "
            "END AS regime_dominio "
            "FROM bethadba.geempre e "
            "LEFT JOIN bethadba.EFPARAMETRO_VIGENCIA ef "
            "  ON ef.codi_emp = e.codi_emp "
            "  AND ef.VIGENCIA_PAR = ("
            "    SELECT MAX(ef2.VIGENCIA_PAR) FROM bethadba.EFPARAMETRO_VIGENCIA ef2 "
            "    WHERE ef2.codi_emp = e.codi_emp"
            "  ) "
            "LEFT JOIN bethadba.FOVIGENCIA_REGIME fo "
            "  ON fo.CODI_EMP = e.codi_emp "
            "  AND fo.COMPETENCIA = ("
            "    SELECT MAX(fo2.COMPETENCIA) FROM bethadba.FOVIGENCIA_REGIME fo2 "
            "    WHERE fo2.CODI_EMP = e.codi_emp"
            "  ) "
            "WHERE e.stat_emp IN ('A', 'M') "
            "ORDER BY e.codi_emp ASC"
        ),
    ),
    "Q03_SINAIS_COMPETENCIA": QuerySpec(
        query_id="Q03_SINAIS_COMPETENCIA",
        timeout_seconds=15,
        is_heavy=True,
        description="Sinais de movimento fiscal e folha por empresa na competência.",
        sql=(
            "SELECT codi_emp, "
            "SUM(qtd_ent) AS qtd_entradas, SUM(qtd_sai) AS qtd_saidas, "
            "SUM(qtd_srv) AS qtd_servicos, SUM(qtd_fol) AS qtd_folha "
            "FROM ("
            "  SELECT codi_emp, COUNT(*) AS qtd_ent, 0 AS qtd_sai, 0 AS qtd_srv, 0 AS qtd_fol "
            "  FROM bethadba.efentradas WHERE DATA_ENTRADA BETWEEN ? AND ? GROUP BY codi_emp "
            "  UNION ALL "
            "  SELECT codi_emp, 0, COUNT(*), 0, 0 "
            "  FROM bethadba.efsaidas WHERE DATA_SAIDA BETWEEN ? AND ? GROUP BY codi_emp "
            "  UNION ALL "
            "  SELECT codi_emp, 0, 0, COUNT(*), 0 "
            "  FROM bethadba.efservicos WHERE DATA_SERVICO BETWEEN ? AND ? GROUP BY codi_emp "
            "  UNION ALL "
            "  SELECT codi_emp, 0, 0, 0, COUNT(*) "
            "  FROM bethadba.fomovtoserv WHERE data = ? AND SIMULACAO = 0 GROUP BY codi_emp"
            ") s GROUP BY codi_emp"
        ),
    ),
    "Q03B_SINAIS_COMPETENCIA_EMPRESA": QuerySpec(
        query_id="Q03B_SINAIS_COMPETENCIA_EMPRESA",
        timeout_seconds=15,
        is_heavy=True,
        description="Sinais de movimento fiscal e folha filtrados no SQL para uma única empresa (codi_emp).",
        sql=(
            "SELECT codi_emp, "
            "SUM(qtd_ent) AS qtd_entradas, SUM(qtd_sai) AS qtd_saidas, "
            "SUM(qtd_srv) AS qtd_servicos, SUM(qtd_fol) AS qtd_folha "
            "FROM ("
            "  SELECT codi_emp, COUNT(*) AS qtd_ent, 0 AS qtd_sai, 0 AS qtd_srv, 0 AS qtd_fol "
            "  FROM bethadba.efentradas WHERE codi_emp = ? AND DATA_ENTRADA BETWEEN ? AND ? GROUP BY codi_emp "
            "  UNION ALL "
            "  SELECT codi_emp, 0, COUNT(*), 0, 0 "
            "  FROM bethadba.efsaidas WHERE codi_emp = ? AND DATA_SAIDA BETWEEN ? AND ? GROUP BY codi_emp "
            "  UNION ALL "
            "  SELECT codi_emp, 0, 0, COUNT(*), 0 "
            "  FROM bethadba.efservicos WHERE codi_emp = ? AND DATA_SERVICO BETWEEN ? AND ? GROUP BY codi_emp "
            "  UNION ALL "
            "  SELECT codi_emp, 0, 0, 0, COUNT(*) "
            "  FROM bethadba.fomovtoserv WHERE codi_emp = ? AND data = ? AND SIMULACAO = 0 GROUP BY codi_emp"
            ") s GROUP BY codi_emp"
        ),
    ),
    "Q04_FISCAL_RESUMO_TRIBUTARIO": QuerySpec(
        query_id="Q04_FISCAL_RESUMO_TRIBUTARIO",
        timeout_seconds=15,
        is_heavy=True,
        description="Resumo tributário de saídas e entradas por CFOP/CST/NCM com ICMS, PIS e COFINS filtrando codi_emp.",
        sql=(
            "SELECT s.codi_emp, 'SAIDA' AS tipo_op, m.cfop_msp AS cfop, m.cst_msp AS cst, p.cncm_pdi AS ncm, "
            "COUNT(*) AS qtd_docs, SUM(m.VALOR_CONTABIL_MSP) AS valor_contabil, "
            "SUM(m.bicms_msp) AS base_calculo, SUM(m.valor_icms_msp) AS valor_icms, "
            "SUM(COALESCE(m.valor_pis_msp, 0)) AS valor_pis, "
            "SUM(COALESCE(m.valor_cofins_msp, 0)) AS valor_cofins "
            "FROM bethadba.efmvspro m "
            "JOIN bethadba.efsaidas s ON s.codi_emp = m.codi_emp AND s.codi_sai = m.codi_sai "
            "LEFT JOIN bethadba.efprodutos p ON p.codi_emp = m.codi_emp AND p.codi_pdi = m.codi_pdi "
            "WHERE m.codi_emp = ? AND m.data_msp BETWEEN ? AND ? "
            "AND COALESCE(s.cancelada_sai, 'N') <> 'S' "
            "GROUP BY s.codi_emp, m.cfop_msp, m.cst_msp, p.cncm_pdi "
            "UNION ALL "
            "SELECT m.codi_emp, 'ENTRADA' AS tipo_op, m.cfop_mep AS cfop, m.cst_mep AS cst, p.cncm_pdi AS ncm, "
            "COUNT(*) AS qtd_docs, SUM(COALESCE(m.VALOR_CONTABIL_MEP, 0)) AS valor_contabil, "
            "SUM(COALESCE(m.bicms_mep, 0)) AS base_calculo, SUM(COALESCE(m.valor_icms_mep, 0)) AS valor_icms, "
            "SUM(COALESCE(m.valor_pis_mep, 0)) AS valor_pis, "
            "SUM(COALESCE(m.valor_cofins_mep, 0)) AS valor_cofins "
            "FROM bethadba.efmvepro m "
            "LEFT JOIN bethadba.efprodutos p ON p.codi_emp = m.codi_emp AND p.codi_pdi = m.codi_pdi "
            "WHERE m.codi_emp = ? AND m.data_mep BETWEEN ? AND ? "
            "GROUP BY m.codi_emp, m.cfop_mep, m.cst_mep, p.cncm_pdi"
        ),
    ),
    "Q05_APURACOES_GUIAS": QuerySpec(
        query_id="Q05_APURACOES_GUIAS",
        timeout_seconds=15,
        is_heavy=True,
        description="Saldos apurados de impostos por empresa/competência.",
        sql=(
            "SELECT CODI_EMP AS codi_emp, IMPOSTO AS tributo, "
            "SUM(CASE WHEN COALESCE(SALDO, 0) > 0 THEN SALDO ELSE COALESCE(PRINCIPAL, 0) END) AS valor_apurado, "
            "MAX(VENCTO) AS vencimento "
            "FROM bethadba.EFVIMPOSTOS_A_PAGAR "
            "WHERE CODI_EMP = ? AND COMPETENCIA = ? "
            "GROUP BY CODI_EMP, IMPOSTO"
        ),
    ),
    "Q06_CONTABIL_SALDOS_MES": QuerySpec(
        query_id="Q06_CONTABIL_SALDOS_MES",
        timeout_seconds=15,
        is_heavy=True,
        description="Saldos mensais agregados por conta analítica ativa (suporta plano próprio ou compartilhado via ctparmto.codi_emp_his).",
        sql=(
            "SELECT l.codi_emp, c.codi_cta AS codigo_conta, c.clas_cta AS classificacao, "
            "c.nome_cta AS nome_conta, "
            "SUM(CASE WHEN l.cdeb_lan = c.codi_cta THEN l.vlor_lan ELSE 0 END) AS debitos, "
            "SUM(CASE WHEN l.ccre_lan = c.codi_cta THEN l.vlor_lan ELSE 0 END) AS creditos "
            "FROM bethadba.ctlancto l "
            "LEFT JOIN bethadba.ctparmto par ON par.codi_emp = l.codi_emp "
            "JOIN bethadba.ctcontas c ON c.codi_emp = CASE "
            "  WHEN EXISTS (SELECT 1 FROM bethadba.ctcontas c0 WHERE c0.codi_emp = l.codi_emp) THEN l.codi_emp "
            "  ELSE COALESCE(par.codi_emp_his, l.codi_emp) END "
            "  AND (l.cdeb_lan = c.codi_cta OR l.ccre_lan = c.codi_cta) "
            "WHERE l.codi_emp = ? AND c.tipo_cta = 'A' AND c.SITUACAO_CTA = 'A' "
            "AND l.data_lan BETWEEN ? AND ? "
            "GROUP BY l.codi_emp, c.codi_cta, c.clas_cta, c.nome_cta"
        ),
    ),
    "Q07_FOLHA_AGREGADA_MES": QuerySpec(
        query_id="Q07_FOLHA_AGREGADA_MES",
        timeout_seconds=15,
        is_heavy=True,
        description="Indicadores agregados de folha, guia INSS completa (FOVGUIAINSS com deduções/retenções) e eventos DP sem PII nominal.",
        sql=(
            "SELECT m.codi_emp, "
            "COUNT(DISTINCT m.i_empregados) AS qtd_ativos, "
            "COALESCE(SUM(m.valor_cal), 0) AS total_proventos, "
            "COALESCE((SELECT SUM(COALESCE(g.TOTAL_GUIA, 0)) FROM bethadba.FOVGUIAINSS g "
            "  WHERE g.CODI_EMP = m.codi_emp AND g.COMPETENCIA BETWEEN ? AND ?), 0) AS valor_inss, "
            "COALESCE((SELECT SUM(COALESCE(g.VALOR_INSS, 0)) FROM bethadba.FOVGUIAINSS g "
            "  WHERE g.CODI_EMP = m.codi_emp AND g.COMPETENCIA BETWEEN ? AND ?), 0) AS valor_inss_base, "
            "COALESCE((SELECT SUM(COALESCE(g.TERCEIROS_GUIA, 0)) FROM bethadba.FOVGUIAINSS g "
            "  WHERE g.CODI_EMP = m.codi_emp AND g.COMPETENCIA BETWEEN ? AND ?), 0) AS valor_terceiros, "
            "COALESCE((SELECT SUM(COALESCE(g.DEDUCOES_COMP_SF, 0) + COALESCE(g.DEDUCOES_COMP_SM, 0) + COALESCE(g.DEDUCOES_COMP_SP, 0)) "
            "  FROM bethadba.FOVGUIAINSS g WHERE g.CODI_EMP = m.codi_emp AND g.COMPETENCIA BETWEEN ? AND ?), 0) AS deducoes_inss, "
            "COALESCE((SELECT SUM(COALESCE(g.RETENCAO_MES_COMP, 0) + COALESCE(g.RETENCAO_COMP_100, 0) + COALESCE(g.RETENCAO_COMP_30, 0)) "
            "  FROM bethadba.FOVGUIAINSS g WHERE g.CODI_EMP = m.codi_emp AND g.COMPETENCIA BETWEEN ? AND ?), 0) AS retencao_lei_9711, "
            "COALESCE((SELECT SUM(COALESCE(g.COOPERATIVAS, 0)) FROM bethadba.FOVGUIAINSS g "
            "  WHERE g.CODI_EMP = m.codi_emp AND g.COMPETENCIA BETWEEN ? AND ?), 0) AS cooperativas_inss, "
            "COALESCE((SELECT SUM(COALESCE(g.MULTA, 0)) FROM bethadba.FOVGUIAINSS g "
            "  WHERE g.CODI_EMP = m.codi_emp AND g.COMPETENCIA BETWEEN ? AND ?), 0) AS multa_inss, "
            "COALESCE((SELECT COUNT(*) FROM bethadba.foempregados e "
            "  WHERE e.codi_emp = m.codi_emp AND e.admissao BETWEEN ? AND ?), 0) AS qtd_admissoes, "
            "COALESCE((SELECT COUNT(*) FROM bethadba.forescisoes r "
            "  WHERE r.codi_emp = m.codi_emp AND r.demissao BETWEEN ? AND ?), 0) AS qtd_rescisoes, "
            "COALESCE((SELECT COUNT(*) FROM bethadba.FOFERIAS_GOZO f "
            "  WHERE f.CODI_EMP = m.codi_emp AND f.GOZO_INICIO BETWEEN ? AND ?), 0) AS qtd_ferias, "
            "CASE WHEN EXISTS (SELECT 1 FROM bethadba.foempregados e2 "
            "  WHERE e2.codi_emp = m.codi_emp AND e2.evento_prolabore IS NOT NULL) THEN 1 ELSE 0 END AS possui_prolabore "
            "FROM bethadba.fomovtoserv m "
            "WHERE m.codi_emp = ? AND m.data = ? AND m.SIMULACAO = 0 "
            "GROUP BY m.codi_emp"
        ),
    ),
    "Q08_CHECK_PARTICAO_HASH": QuerySpec(
        query_id="Q08_CHECK_PARTICAO_HASH",
        timeout_seconds=15,
        is_heavy=True,
        description="Reconciliação leve por contagem/soma/MAX(pk) por empresa e competência.",
        sql=(
            "SELECT codi_emp, COUNT(*) AS qtd_saidas, "
            "COALESCE(SUM(vcon_sai), 0) AS soma_saidas, COALESCE(MAX(codi_sai), 0) AS max_pk "
            "FROM bethadba.efsaidas "
            "WHERE codi_emp = ? AND DATA_SAIDA BETWEEN ? AND ? "
            "GROUP BY codi_emp"
        ),
    ),
    "Q09_FISCAL_DOCS_AUDITORIA": QuerySpec(
        query_id="Q09_FISCAL_DOCS_AUDITORIA",
        timeout_seconds=15,
        is_heavy=True,
        description="Detalhamento nota a nota de saídas (NF, série, modelo, emissão, chave, participante, CFOP/CST/NCM).",
        sql=(
            "SELECT TOP 500 "
            "s.codi_emp, s.codi_sai, 'SAIDA' AS tipo_op, "
            "s.nume_sai AS numero_nf, s.seri_sai AS serie, CAST(s.codi_esp AS VARCHAR(20)) AS modelo_doc, "
            "s.ddoc_sai AS data_emissao, s.dsai_sai AS data_entrada_saida, "
            "s.chave_nfe_sai AS chave_nfe, s.cancelada_sai AS cancelada, s.situ_sai AS situacao, "
            "c.cgce_cli AS cnpj_participante, c.nome_cli AS nome_participante, s.sigl_est AS uf, "
            "m.cfop_msp AS cfop, m.cst_msp AS cst, p.cncm_pdi AS ncm, "
            "SUM(m.VALOR_CONTABIL_MSP) AS valor_contabil, "
            "SUM(m.bicms_msp) AS base_calculo, SUM(m.valor_icms_msp) AS valor_icms "
            "FROM bethadba.efmvspro m "
            "JOIN bethadba.efsaidas s ON s.codi_emp = m.codi_emp AND s.codi_sai = m.codi_sai "
            "LEFT JOIN bethadba.efclientes c ON c.codi_emp = s.codi_emp AND c.codi_cli = s.codi_cli "
            "LEFT JOIN bethadba.efprodutos p ON p.codi_emp = m.codi_emp AND p.codi_pdi = m.codi_pdi "
            "WHERE m.codi_emp = ? AND m.data_msp BETWEEN ? AND ? "
            "GROUP BY "
            "s.codi_emp, s.codi_sai, s.nume_sai, s.seri_sai, s.codi_esp, "
            "s.ddoc_sai, s.dsai_sai, s.chave_nfe_sai, s.cancelada_sai, s.situ_sai, "
            "c.cgce_cli, c.nome_cli, s.sigl_est, m.cfop_msp, m.cst_msp, p.cncm_pdi "
            "ORDER BY s.ddoc_sai DESC, s.nume_sai DESC"
        ),
    ),
    "Q10_FISCAL_CANCELADAS_DENEGADAS": QuerySpec(
        query_id="Q10_FISCAL_CANCELADAS_DENEGADAS",
        timeout_seconds=15,
        is_heavy=True,
        description="Notas fiscais canceladas ou denegadas (saídas, entradas e serviços) por empresa e competência.",
        sql=(
            "SELECT TOP 500 codi_emp, codi_doc, tipo_op, numero_nf, serie, data_emissao, "
            "chave_nfe, cancelada, situacao, valor_contabil "
            "FROM ("
            "  SELECT codi_emp, codi_sai AS codi_doc, 'SAIDA' AS tipo_op, "
            "  CAST(nume_sai AS VARCHAR(30)) AS numero_nf, seri_sai AS serie, "
            "  ddoc_sai AS data_emissao, chave_nfe_sai AS chave_nfe, "
            "  COALESCE(cancelada_sai, 'N') AS cancelada, CAST(situ_sai AS VARCHAR(10)) AS situacao, "
            "  vcon_sai AS valor_contabil "
            "  FROM bethadba.efsaidas "
            "  WHERE codi_emp = ? AND dsai_sai BETWEEN ? AND ? "
            "  AND (cancelada_sai = 'S' OR situ_sai IN ('C', 'D', '2', '3', '4', '5')) "
            "  UNION ALL "
            "  SELECT codi_emp, codi_ent AS codi_doc, 'ENTRADA' AS tipo_op, "
            "  CAST(codi_ent AS VARCHAR(30)) AS numero_nf, '' AS serie, "
            "  ddoc_ent AS data_emissao, chave_nfe_ent AS chave_nfe, "
            "  'S' AS cancelada, CAST(situ_ent AS VARCHAR(10)) AS situacao, "
            "  vcon_ent AS valor_contabil "
            "  FROM bethadba.efentradas "
            "  WHERE codi_emp = ? AND dent_ent BETWEEN ? AND ? "
            "  AND situ_ent IN ('C', 'D', '2', '3', '4', '5') "
            "  UNION ALL "
            "  SELECT codi_emp, codi_ser AS codi_doc, 'SERVICO' AS tipo_op, "
            "  CAST(codi_ser AS VARCHAR(30)) AS numero_nf, '' AS serie, "
            "  ddoc_ser AS data_emissao, chave_eletronica AS chave_nfe, "
            "  'S' AS cancelada, 'C' AS situacao, vcon_ser AS valor_contabil "
            "  FROM bethadba.efservicos "
            "  WHERE codi_emp = ? AND dser_ser BETWEEN ? AND ? AND cancelada_ser = 'S'"
            ") d ORDER BY data_emissao DESC"
        ),
    ),
    "Q11_FISCAL_SERVICOS_RETENCOES": QuerySpec(
        query_id="Q11_FISCAL_SERVICOS_RETENCOES",
        timeout_seconds=15,
        is_heavy=True,
        description="Serviços prestados/tomados com fatos geradores de retenção (IRRF, CSRF) e guias DARF/IRRF.",
        sql=(
            "SELECT s.codi_emp, 'SERVICO_RETENCAO' AS tipo_op, "
            "CAST(COALESCE(s.cfps_ser, '') AS VARCHAR(10)) AS cfop, "
            "COUNT(*) AS qtd_docs, SUM(COALESCE(s.vcon_ser, 0)) AS valor_contabil, "
            "SUM(CASE WHEN COALESCE(s.fatoirrf_ser, 'N') = 'S' OR COALESCE(s.fatocrf_ser, 'N') = 'S' "
            "  THEN COALESCE(s.vcon_ser, 0) ELSE 0 END) AS base_retencao, "
            "COALESCE((SELECT SUM(CASE WHEN COALESCE(d.SALDO_DEVEDOR, 0) > 0 THEN d.SALDO_DEVEDOR ELSE COALESCE(d.VALOR_ABERTO, 0) END) "
            "  FROM bethadba.EFVDARF_IRRF d WHERE d.CODI_EMP = s.codi_emp AND d.DATA_SIM = ?), 0) AS retencoes "
            "FROM bethadba.efservicos s "
            "WHERE s.codi_emp = ? AND s.dser_ser BETWEEN ? AND ? "
            "AND COALESCE(s.cancelada_ser, 'N') <> 'S' "
            "GROUP BY s.codi_emp, s.cfps_ser"
        ),
    ),
    "Q12_ICMS_SALDO_CREDOR_ANTERIOR": QuerySpec(
        query_id="Q12_ICMS_SALDO_CREDOR_ANTERIOR",
        timeout_seconds=15,
        is_heavy=False,
        description="Saldos anteriores de ICMS/IPI em EFVIMPOSTOS_A_PAGAR e contas contábeis de ICMS a recuperar.",
        sql=(
            "SELECT CODI_EMP AS codi_emp, 'ICMS_SALDO_CREDOR_ANT' AS tributo, "
            "SUM(CASE WHEN COALESCE(SALDO, 0) < 0 THEN ABS(SALDO) ELSE 0 END) AS valor_apurado, "
            "MAX(COMPETENCIA) AS competencia_ref "
            "FROM bethadba.EFVIMPOSTOS_A_PAGAR "
            "WHERE CODI_EMP = ? AND COMPETENCIA < ? "
            "AND (UPPER(IMPOSTO) LIKE '%ICMS%' OR UPPER(IMPOSTO) LIKE '%IPI%') "
            "GROUP BY CODI_EMP"
        ),
    ),
    "Q13_FISCAL_PRODUTOS_ST": QuerySpec(
        query_id="Q13_FISCAL_PRODUTOS_ST",
        timeout_seconds=15,
        is_heavy=True,
        description="Movimentação agregada por produto (saídas e entradas) para auditoria de ICMS-ST.",
        sql=(
            "SELECT m.codi_emp, 'SAIDA' AS tipo_op, "
            "CAST(m.codi_pdi AS VARCHAR(60)) AS codigo_produto, "
            "p.desc_pdi AS descricao_produto, p.cncm_pdi AS ncm, "
            "m.cfop_msp AS cfop, m.cst_msp AS cst, "
            "COUNT(*) AS qtd_docs, SUM(COALESCE(m.VALOR_CONTABIL_MSP, 0)) AS valor_contabil, "
            "SUM(COALESCE(m.valor_icms_msp, 0)) AS valor_icms, "
            "SUM(COALESCE(m.valor_subtri_msp, 0)) AS valor_icms_st, "
            "CAST(MAX(m.data_msp) AS VARCHAR(20)) AS ultima_movimentacao "
            "FROM bethadba.efmvspro m "
            "JOIN bethadba.efsaidas s ON s.codi_emp = m.codi_emp AND s.codi_sai = m.codi_sai "
            "LEFT JOIN bethadba.efprodutos p ON p.codi_emp = m.codi_emp AND p.codi_pdi = m.codi_pdi "
            "WHERE m.codi_emp = ? AND m.data_msp BETWEEN ? AND ? "
            "AND COALESCE(s.cancelada_sai, 'N') <> 'S' "
            "GROUP BY m.codi_emp, m.codi_pdi, p.desc_pdi, p.cncm_pdi, m.cfop_msp, m.cst_msp "
            "UNION ALL "
            "SELECT m.codi_emp, 'ENTRADA' AS tipo_op, "
            "CAST(m.codi_pdi AS VARCHAR(60)) AS codigo_produto, "
            "p.desc_pdi AS descricao_produto, p.cncm_pdi AS ncm, "
            "m.cfop_mep AS cfop, m.cst_mep AS cst, "
            "COUNT(*) AS qtd_docs, SUM(COALESCE(m.VALOR_CONTABIL_MEP, 0)) AS valor_contabil, "
            "SUM(COALESCE(m.valor_icms_mep, 0)) AS valor_icms, "
            "SUM(COALESCE(m.valor_subtri_mep, 0)) AS valor_icms_st, "
            "CAST(MAX(m.data_mep) AS VARCHAR(20)) AS ultima_movimentacao "
            "FROM bethadba.efmvepro m "
            "LEFT JOIN bethadba.efprodutos p ON p.codi_emp = m.codi_emp AND p.codi_pdi = m.codi_pdi "
            "WHERE m.codi_emp = ? AND m.data_mep BETWEEN ? AND ? "
            "GROUP BY m.codi_emp, m.codi_pdi, p.desc_pdi, p.cncm_pdi, m.cfop_mep, m.cst_mep"
        ),
    ),
    "Q13B_FISCAL_ENTRADAS_PRODUTOS_ST": QuerySpec(
        query_id="Q13B_FISCAL_ENTRADAS_PRODUTOS_ST",
        timeout_seconds=15,
        is_heavy=True,
        description="Carga retroativa de entradas por produto (6 meses) para auditoria de ICMS-ST.",
        sql=(
            "SELECT m.codi_emp, 'ENTRADA' AS tipo_op, "
            "CAST(m.codi_pdi AS VARCHAR(60)) AS codigo_produto, "
            "p.desc_pdi AS descricao_produto, p.cncm_pdi AS ncm, "
            "m.cfop_mep AS cfop, m.cst_mep AS cst, "
            "COUNT(*) AS qtd_docs, SUM(COALESCE(m.VALOR_CONTABIL_MEP, 0)) AS valor_contabil, "
            "SUM(COALESCE(m.valor_icms_mep, 0)) AS valor_icms, "
            "SUM(COALESCE(m.valor_subtri_mep, 0)) AS valor_icms_st, "
            "CAST(MAX(m.data_mep) AS VARCHAR(20)) AS ultima_movimentacao "
            "FROM bethadba.efmvepro m "
            "LEFT JOIN bethadba.efprodutos p ON p.codi_emp = m.codi_emp AND p.codi_pdi = m.codi_pdi "
            "WHERE m.codi_emp = ? AND m.data_mep BETWEEN ? AND ? "
            "GROUP BY m.codi_emp, m.codi_pdi, p.desc_pdi, p.cncm_pdi, m.cfop_mep, m.cst_mep"
        ),
    ),
    "Q14_SIMPLES_APURACAO_MENSAL": QuerySpec(
        query_id="Q14_SIMPLES_APURACAO_MENSAL",
        timeout_seconds=15,
        is_heavy=False,
        description="Apuração mensal oficial do Simples Nacional (efsdoimp_simples_nacional) por anexo/faixa.",
        sql=(
            "SELECT codi_emp, data_sim, anexo, secao, tabela, faixa, "
            "COALESCE(basen, 0) AS basen, COALESCE(bases, 0) AS bases, COALESCE(basee, 0) AS basee, "
            "COALESCE(valorn, 0) AS valorn, COALESCE(valors, 0) AS valors, COALESCE(valore, 0) AS valore, "
            "COALESCE(aliquotan, 0) AS aliquotan, "
            "COALESCE(ALIQUOTA_EFETIVA_CALCULADA, 0) AS aliquota_efetiva_calculada, "
            "TIPO_RECEITA AS tipo_receita "
            "FROM bethadba.efsdoimp_simples_nacional "
            "WHERE codi_emp = ? AND data_sim = ? AND anexo > 0 "
            "ORDER BY anexo ASC, secao ASC, tabela ASC, faixa ASC"
        ),
    ),
    "Q15_SIMPLES_RBT12_ANTERIOR": QuerySpec(
        query_id="Q15_SIMPLES_RBT12_ANTERIOR",
        timeout_seconds=15,
        is_heavy=False,
        description="Receita bruta dos últimos 12 meses anteriores (RBT12) a partir de efsdoimp_simples_nacional (anexo > 0).",
        sql=(
            "SELECT codi_emp, data_sim AS periodo, "
            "SUM(COALESCE(basen, 0) + COALESCE(bases, 0) + COALESCE(basee, 0)) AS valor, "
            "SUM(COALESCE(basen, 0) + COALESCE(bases, 0)) AS receita_mercado_interno, "
            "SUM(COALESCE(basee, 0)) AS receita_exportacao "
            "FROM bethadba.efsdoimp_simples_nacional "
            "WHERE codi_emp = ? AND anexo > 0 AND data_sim BETWEEN ? AND ? "
            "GROUP BY codi_emp, data_sim "
            "ORDER BY data_sim ASC"
        ),
    ),
    "Q16_SIMPLES_FOLHA_ANTERIOR": QuerySpec(
        query_id="Q16_SIMPLES_FOLHA_ANTERIOR",
        timeout_seconds=15,
        is_heavy=False,
        description="Folha de salários e CPP dos últimos 12 meses anteriores para apuração do Fator R.",
        sql=(
            "SELECT codi_emp, periodo, "
            "COALESCE(valor, 0) AS valor, "
            "COALESCE(VALOR_INSS_CPP, 0) AS valor_inss_cpp, "
            "conferido "
            "FROM bethadba.efsimples_nacional_folha_anterior "
            "WHERE codi_emp = ? AND periodo BETWEEN ? AND ? "
            "ORDER BY periodo ASC"
        ),
    ),
    "Q17_SIMPLES_MONOFASICO": QuerySpec(
        query_id="Q17_SIMPLES_MONOFASICO",
        timeout_seconds=15,
        is_heavy=False,
        description="Agregado mensal de itens monofásicos de PIS/COFINS no Simples Nacional.",
        sql=(
            "SELECT CODI_EMP AS codi_emp, ANEXO AS anexo, SECAO AS secao, TABELA AS tabela, "
            "CODI_ACU AS codi_acu, TRIBUTACAO_PISCOFINS_TIPO AS tributacao_piscofins_tipo, "
            "SUM(COALESCE(VALOR, 0)) AS valor "
            "FROM bethadba.EFMVSPRO_SIMPLES_NACIONAL_MONOFASICO "
            "WHERE CODI_EMP = ? AND COMPETENCIA = ? "
            "GROUP BY CODI_EMP, ANEXO, SECAO, TABELA, CODI_ACU, TRIBUTACAO_PISCOFINS_TIPO"
        ),
    ),
    "Q18_ICMS_AJUSTES_APURACAO": QuerySpec(
        query_id="Q18_ICMS_AJUSTES_APURACAO",
        timeout_seconds=15,
        is_heavy=False,
        description=(
            "Ajustes completos de apuração estadual de ICMS/MG: movimentos manuais, "
            "crédito presumido, sub-apuração, incentivo RET e EFSDOIMP_ESTADUAL_MG."
        ),
        sql=(
            "SELECT m.CODI_EMP AS codi_emp, "
            "CASE "
            "  WHEN UPPER(COALESCE(a.nome_aju, '')) LIKE '%PRESUM%' THEN 'ICMS_CREDITO_PRESUMIDO' "
            "  WHEN UPPER(COALESCE(a.nome_aju, '')) LIKE '%ESTORN%DEB%' THEN 'ICMS_ESTORNO_DEBITO' "
            "  WHEN UPPER(COALESCE(a.nome_aju, '')) LIKE '%ESTORN%CRED%' THEN 'ICMS_ESTORNO_CREDITO' "
            "  WHEN UPPER(COALESCE(a.nome_aju, '')) LIKE '%DEDU%' THEN 'ICMS_DEDUCOES' "
            "  WHEN UPPER(COALESCE(a.oper_aju, '')) IN ('D', 'OD', '1') THEN 'ICMS_OUTROS_DEBITOS' "
            "  ELSE 'ICMS_OUTROS_CREDITOS' "
            "END AS tributo, "
            "COALESCE(m.VALOR, 0) AS valor_apurado, "
            "COALESCE(a.nome_aju, m.OBSERVACAO, 'AJUSTE_MG') AS descricao "
            "FROM bethadba.EFMOVIMENTO_AJUSTE_ESTADUAL_MG m "
            "LEFT JOIN bethadba.efajustes a "
            "  ON a.codi_emp = m.CODI_EMP AND a.codi_aju = m.CODI_AJU "
            "WHERE m.CODI_EMP = ? AND m.DATA_AJUSTE BETWEEN ? AND ? "
            "UNION ALL "
            "SELECT cp.CODI_EMP AS codi_emp, "
            "'ICMS_CREDITO_PRESUMIDO' AS tributo, "
            "COALESCE(SUM(cp.VALOR_CREDITO_PRESUMIDO), 0) AS valor_apurado, "
            "'CREDITO_PRESUMIDO_MG' AS descricao "
            "FROM bethadba.EFSDOIMP_ESTADUAL_MG_CREDITO_PRESUMIDO cp "
            "WHERE cp.CODI_EMP = ? AND cp.DATA_SIM BETWEEN ? AND ? "
            "GROUP BY cp.CODI_EMP "
            "HAVING COALESCE(SUM(cp.VALOR_CREDITO_PRESUMIDO), 0) > 0 "
            "UNION ALL "
            "SELECT r.CODI_EMP AS codi_emp, "
            "'ICMS_CREDITO_PRESUMIDO' AS tributo, "
            "COALESCE(SUM(COALESCE(r.CREDITO_PRESUMIDO_RET, 0)), 0) AS valor_apurado, "
            "'CREDITO_PRESUMIDO_RET_MG' AS descricao "
            "FROM bethadba.EFSDOIMP_MG_SUB_APURACAO_INCENTIVO_RET r "
            "WHERE r.CODI_EMP = ? AND r.DATA_SIM BETWEEN ? AND ? "
            "GROUP BY r.CODI_EMP "
            "HAVING COALESCE(SUM(COALESCE(r.CREDITO_PRESUMIDO_RET, 0)), 0) > 0 "
            "UNION ALL "
            "SELECT r.CODI_EMP AS codi_emp, "
            "'ICMS_ESTORNO_CREDITO' AS tributo, "
            "COALESCE(SUM(COALESCE(r.CREDITO_VINCULADO_OP_ALCANCADA_CRED_PRES_NORM_RET, 0)), 0) AS valor_apurado, "
            "'ESTORNO_CRED_RET_MG' AS descricao "
            "FROM bethadba.EFSDOIMP_MG_SUB_APURACAO_INCENTIVO_RET r "
            "WHERE r.CODI_EMP = ? AND r.DATA_SIM BETWEEN ? AND ? "
            "GROUP BY r.CODI_EMP "
            "HAVING COALESCE(SUM(COALESCE(r.CREDITO_VINCULADO_OP_ALCANCADA_CRED_PRES_NORM_RET, 0)), 0) > 0 "
            "UNION ALL "
            "SELECT sa.CODI_EMP AS codi_emp, "
            "'ICMS_SUB_APURACAO_RET' AS tributo, "
            "COALESCE(SUM(COALESCE(sa.SALDO_RECOLHER, 0)), 0) AS valor_apurado, "
            "'SUB_APURACAO_RET_GUIA_MG' AS descricao "
            "FROM bethadba.EFSDOIMP_MG_SUB_APURACAO sa "
            "WHERE sa.CODI_EMP = ? AND sa.DATA_SIM BETWEEN ? AND ? "
            "GROUP BY sa.CODI_EMP "
            "HAVING COALESCE(SUM(COALESCE(sa.SALDO_RECOLHER, 0)), 0) > 0 "
            "UNION ALL "
            "SELECT sa.CODI_EMP AS codi_emp, "
            "'ICMS_OUTROS_CREDITOS' AS tributo, "
            "COALESCE(SUM(COALESCE(sa.OUTROS_CREDITOS, 0) + COALESCE(sa.ESTORNO_DEBITOS, 0) "
            "  + COALESCE(sa.SALDO_CREDOR_ANTERIOR, 0) + COALESCE(sa.VALOR_ESTORNO_CREDITO_ESTORNO, 0)), 0) AS valor_apurado, "
            "'SUB_APURACAO_CREDITOS_MG' AS descricao "
            "FROM bethadba.EFSDOIMP_MG_SUB_APURACAO sa "
            "WHERE sa.CODI_EMP = ? AND sa.DATA_SIM BETWEEN ? AND ? "
            "GROUP BY sa.CODI_EMP "
            "HAVING COALESCE(SUM(COALESCE(sa.OUTROS_CREDITOS, 0) + COALESCE(sa.ESTORNO_DEBITOS, 0) "
            "  + COALESCE(sa.SALDO_CREDOR_ANTERIOR, 0) + COALESCE(sa.VALOR_ESTORNO_CREDITO_ESTORNO, 0)), 0) > 0 "
            "UNION ALL "
            "SELECT sa.CODI_EMP AS codi_emp, "
            "'ICMS_OUTROS_DEBITOS' AS tributo, "
            "COALESCE(SUM(COALESCE(sa.OUTROS_DEBITOS, 0) + COALESCE(sa.ESTORNO_CREDITOS, 0)), 0) AS valor_apurado, "
            "'SUB_APURACAO_DEBITOS_MG' AS descricao "
            "FROM bethadba.EFSDOIMP_MG_SUB_APURACAO sa "
            "WHERE sa.CODI_EMP = ? AND sa.DATA_SIM BETWEEN ? AND ? "
            "GROUP BY sa.CODI_EMP "
            "HAVING COALESCE(SUM(COALESCE(sa.OUTROS_DEBITOS, 0) + COALESCE(sa.ESTORNO_CREDITOS, 0)), 0) > 0 "
            "UNION ALL "
            "SELECT e.CODI_EMP AS codi_emp, "
            "'ICMS_OUTROS_CREDITOS' AS tributo, "
            "COALESCE(SUM("
            "  COALESCE(e.CREDITO_CONFORME_ALIQUOTA_SN, 0) "
            "  + COALESCE(e.CREDITO_ICMS_RECEBIDO_PRODUTOR_RURAL, 0) "
            "  + COALESCE(e.CREDITO_ATIVO_IMOBILIZADO_ANTERIOR, 0) "
            "  + COALESCE(e.DESCONTO_CONFORME_TERMO_ACEITE_LEI_22549_17, 0) "
            "  + COALESCE(e.OUTROS_CREDITOS_DEVOLUCAO_DIFALI, 0) "
            "  + COALESCE(e.ESTORNO_DEBITO_DEVOLUCAO_COMPRA, 0) "
            "  + COALESCE(e.RECEBIMENTO_CREDITO_POR_TRANSFERENCIA, 0) "
            "  + COALESCE(e.RESTITUICAO_ICMS_OP_ART_66, 0) "
            "  + COALESCE(e.RESTITUICAO_ICMS_ST_ART_23, 0) "
            "  + COALESCE(e.CREDITO_AQUISICAO_COMBUSTIVEL_INSUMO, 0) "
            "  + COALESCE(e.CREDITO_ICMS_ANTECIPADO_OUTRAS_ANTECIPACOES, 0)"
            "), 0) AS valor_apurado, "
            "'EFSDOIMP_ESTADUAL_MG_CRED' AS descricao "
            "FROM bethadba.EFSDOIMP_ESTADUAL_MG e "
            "WHERE e.CODI_EMP = ? AND e.DATA_SIM BETWEEN ? AND ? "
            "GROUP BY e.CODI_EMP "
            "HAVING COALESCE(SUM("
            "  COALESCE(e.CREDITO_CONFORME_ALIQUOTA_SN, 0) "
            "  + COALESCE(e.CREDITO_ICMS_RECEBIDO_PRODUTOR_RURAL, 0) "
            "  + COALESCE(e.CREDITO_ATIVO_IMOBILIZADO_ANTERIOR, 0) "
            "  + COALESCE(e.DESCONTO_CONFORME_TERMO_ACEITE_LEI_22549_17, 0) "
            "  + COALESCE(e.OUTROS_CREDITOS_DEVOLUCAO_DIFALI, 0) "
            "  + COALESCE(e.ESTORNO_DEBITO_DEVOLUCAO_COMPRA, 0) "
            "  + COALESCE(e.RECEBIMENTO_CREDITO_POR_TRANSFERENCIA, 0) "
            "  + COALESCE(e.RESTITUICAO_ICMS_OP_ART_66, 0) "
            "  + COALESCE(e.RESTITUICAO_ICMS_ST_ART_23, 0) "
            "  + COALESCE(e.CREDITO_AQUISICAO_COMBUSTIVEL_INSUMO, 0) "
            "  + COALESCE(e.CREDITO_ICMS_ANTECIPADO_OUTRAS_ANTECIPACOES, 0)"
            "), 0) > 0 "
            "UNION ALL "
            "SELECT e.CODI_EMP AS codi_emp, "
            "'ICMS_ESTORNO_CREDITO' AS tributo, "
            "COALESCE(SUM("
            "  COALESCE(e.ESTORNO_CREDITO_ICMS_RECEBIDO_PRODUTOR_RURAL, 0) "
            "  + COALESCE(e.VALOR_ESTORNO_CREDITO_ESTIMULO, 0) "
            "  + COALESCE(e.ESTORNO_CREDITO_ICMS_ART_71_RICMS, 0) "
            "  + COALESCE(e.ESTORNO_CREDITO_FEM_ICMS_DEVOLUCAO, 0) "
            "  + COALESCE(e.ESTORNO_FEM_MERCADORIAS_CREDITO_PRESUMIDO, 0)"
            "), 0) AS valor_apurado, "
            "'EFSDOIMP_ESTADUAL_MG_ESTORNO' AS descricao "
            "FROM bethadba.EFSDOIMP_ESTADUAL_MG e "
            "WHERE e.CODI_EMP = ? AND e.DATA_SIM BETWEEN ? AND ? "
            "GROUP BY e.CODI_EMP "
            "HAVING COALESCE(SUM("
            "  COALESCE(e.ESTORNO_CREDITO_ICMS_RECEBIDO_PRODUTOR_RURAL, 0) "
            "  + COALESCE(e.VALOR_ESTORNO_CREDITO_ESTIMULO, 0) "
            "  + COALESCE(e.ESTORNO_CREDITO_ICMS_ART_71_RICMS, 0) "
            "  + COALESCE(e.ESTORNO_CREDITO_FEM_ICMS_DEVOLUCAO, 0) "
            "  + COALESCE(e.ESTORNO_FEM_MERCADORIAS_CREDITO_PRESUMIDO, 0)"
            "), 0) > 0"
        ),
    ),
    "Q19_OBRIGACOES_TRANSMISSOES_STATUS": QuerySpec(
        query_id="Q19_OBRIGACOES_TRANSMISSOES_STATUS",
        timeout_seconds=15,
        is_heavy=False,
        description="Status agregado de fechamento/envio eSocial, EFD-Reinf e pagamentos DCTFWeb por empresa e competência.",
        sql=(
            "SELECT CODI_EMP AS codi_emp, 'ESOCIAL' AS obrigacao, "
            "CAST(COALESCE(MAX(STATUS_ESOCIAL), '') AS VARCHAR(30)) AS status_envio, "
            "COUNT(*) AS qtd_eventos, CAST(0 AS DECIMAL(18,2)) AS valor_pago "
            "FROM bethadba.FOESOCIAL_CONTROLE_PERIODOS "
            "WHERE CODI_EMP = ? AND COMPETENCIA BETWEEN ? AND ? "
            "GROUP BY CODI_EMP "
            "UNION ALL "
            "SELECT CODI_EMP AS codi_emp, 'EFD_REINF' AS obrigacao, "
            "CAST(COALESCE(MAX(SITUACAO), '') AS VARCHAR(30)) AS status_envio, "
            "COUNT(*) AS qtd_eventos, CAST(0 AS DECIMAL(18,2)) AS valor_pago "
            "FROM bethadba.EFD_REINF_ENVIO_ARQUIVOS "
            "WHERE CODI_EMP = ? AND COMPETENCIA BETWEEN ? AND ? "
            "AND COALESCE(EVENTO_EXCLUIDO, 'N') <> 'S' "
            "GROUP BY CODI_EMP "
            "UNION ALL "
            "SELECT CODI_EMP AS codi_emp, 'DCTFWEB_PAGTO' AS obrigacao, "
            "CAST(CASE WHEN COUNT(*) > 0 THEN 'PAGO' ELSE '' END AS VARCHAR(30)) AS status_envio, "
            "COUNT(*) AS qtd_eventos, COALESCE(SUM(COALESCE(VALOR_PAGO, 0)), 0) AS valor_pago "
            "FROM bethadba.GEDCTF_WEB_PAGAMENTO "
            "WHERE CODI_EMP = ? AND COMPETENCIA BETWEEN ? AND ? "
            "GROUP BY CODI_EMP"
        ),
    ),
}


def get_query_spec(query_id: str) -> QuerySpec:
    spec = QUERIES_CATALOG.get(query_id)
    if not spec:
        raise ValueError(f"query_id não autorizado na allowlist: {query_id}")
    return spec
