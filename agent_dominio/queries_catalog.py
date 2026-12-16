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
    "Q04_FISCAL_RESUMO_TRIBUTARIO": QuerySpec(
        query_id="Q04_FISCAL_RESUMO_TRIBUTARIO",
        timeout_seconds=15,
        is_heavy=True,
        description="Resumo tributário de saídas por CFOP/CST/NCM filtrando codi_emp.",
        sql=(
            "SELECT s.codi_emp, 'SAIDA' AS tipo_op, m.cfop_msp AS cfop, m.cst_msp AS cst, p.cncm_pdi AS ncm, "
            "COUNT(*) AS qtd_docs, SUM(m.VALOR_CONTABIL_MSP) AS valor_contabil, "
            "SUM(m.bicms_msp) AS base_calculo, SUM(m.valor_icms_msp) AS valor_icms "
            "FROM bethadba.efmvspro m "
            "JOIN bethadba.efsaidas s ON s.codi_emp = m.codi_emp AND s.codi_sai = m.codi_sai "
            "LEFT JOIN bethadba.efprodutos p ON p.codi_emp = m.codi_emp AND p.codi_pdi = m.codi_pdi "
            "WHERE m.codi_emp = ? AND m.data_msp BETWEEN ? AND ? "
            "GROUP BY s.codi_emp, m.cfop_msp, m.cst_msp, p.cncm_pdi"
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
        description="Saldos mensais agregados por conta analítica ativa.",
        sql=(
            "SELECT c.codi_emp, c.codi_cta AS codigo_conta, c.clas_cta AS classificacao, "
            "c.nome_cta AS nome_conta, "
            "SUM(CASE WHEN l.cdeb_lan = c.codi_cta THEN l.vlor_lan ELSE 0 END) AS debitos, "
            "SUM(CASE WHEN l.ccre_lan = c.codi_cta THEN l.vlor_lan ELSE 0 END) AS creditos "
            "FROM bethadba.ctcontas c "
            "JOIN bethadba.ctlancto l ON l.codi_emp = c.codi_emp "
            "  AND (l.cdeb_lan = c.codi_cta OR l.ccre_lan = c.codi_cta) "
            "WHERE c.codi_emp = ? AND c.tipo_cta = 'A' AND c.SITUACAO_CTA = 'A' "
            "AND l.data_lan BETWEEN ? AND ? "
            "GROUP BY c.codi_emp, c.codi_cta, c.clas_cta, c.nome_cta"
        ),
    ),
    "Q07_FOLHA_AGREGADA_MES": QuerySpec(
        query_id="Q07_FOLHA_AGREGADA_MES",
        timeout_seconds=15,
        is_heavy=True,
        description="Indicadores agregados de folha sem PII nominal.",
        sql=(
            "SELECT codi_emp, COUNT(DISTINCT i_empregados) AS qtd_ativos, "
            "SUM(valor_cal) AS total_proventos "
            "FROM bethadba.fomovtoserv "
            "WHERE codi_emp = ? AND data = ? AND SIMULACAO = 0 "
            "GROUP BY codi_emp"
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
}


def get_query_spec(query_id: str) -> QuerySpec:
    spec = QUERIES_CATALOG.get(query_id)
    if not spec:
        raise ValueError(f"query_id não autorizado na allowlist: {query_id}")
    return spec
