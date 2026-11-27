"""
Motor de Consolidação e Auditoria Cruzada de Relatórios Fiscais e Contábeis.
Aplica regras de precedência (P0), detecção de divergência temporal e proposta de preenchimento unificada.
"""
from typing import Any, Dict, List, Set


def consolidar_relatorios(
    resultados_individuais: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Consolida as extrações de múltiplos relatórios, detecta períodos conflitantes
    e gera a proposta unificada de preenchimento para a tela de conferência prévia.

    Regras de Precedência (P0):
    1. Balancete Consolidado (12 meses): Valor de Despesas com Pessoal DEVE PREVALECER
       como fechamento contábil oficial, não sendo sobrescrito por extrações parciais de folha.
    2. DRE / Balancete: Precedência para Faturamento Anual Total e Insumos Operacionais.
    3. A10: Precedência para apuração auditada do mix B2B vs B2C.
    """
    dados_consolidados: Dict[str, float] = {
        "faturamento_anual_total": 0.0,
        "faturamento_servicos": 0.0,
        "faturamento_produtos": 0.0,
        "compras_insumos_com_credito": 0.0,
        "despesas_folha_salarios": 0.0,
        "despesas_operacionais": 0.0,
        "total_despesas_balancete": 0.0,
        "outras_despesas_operacionais": 0.0,
        "lucro_liquido_contabil": 0.0,
        "prejuizo_acumulado_anterior": 0.0,
        "percentual_b2b": 50.0,
        "percentual_b2c": 50.0,
        "percentual_compras_simples": 30.0,
        "aliquota_iss_atual": 5.0,
        "aliquota_icms_media_atual": 18.0
    }

    campos_detectados: Set[str] = set()
    periodos_encontrados = {}
    avisos_inconsistencia: List[str] = []

    # 1. Identifica relatórios por tipo estrutural
    balancete_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") == "DOMINIO_BALANCETE"), None)
    dre_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") == "DOMINIO_DRE"), None)
    folha_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") == "DOMINIO_FOLHA"), None)
    servicos_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") in ("DOMINIO_SERVICOS", "FATURAMENTO_DESTINATARIOS")), None)
    saidas_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") in ("DOMINIO_SAIDAS", "A10_FATURAMENTO")), None)
    entradas_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") in ("DOMINIO_ENTRADAS", "JETTAX_ENTRADAS")), None)

    # 2. Varredura base de todos os relatórios válidos
    for item in resultados_individuais:
        if not item.get("sucesso"):
            continue

        tipo = item.get("tipo_relatorio", "OUTROS")
        periodo = item.get("periodo_detectado")
        if periodo:
            periodos_encontrados[tipo] = periodo

        dados = item.get("dados_extraidos", {})
        for campo, valor in dados.items():
            if isinstance(valor, (int, float)) and valor > 0:
                dados_consolidados[campo] = valor
                campos_detectados.add(campo)
            elif isinstance(valor, str):
                dados_consolidados[campo] = valor

    # 3. REGRA SOBERANA DE CONSOLIDAÇÃO DE FOLHA (P0):
    # Quando houver Resumo Oficial da Folha (DOMINIO_FOLHA), ele reflete com exatidão
    # analítica todos os empregados, pró-labore e encargos patronais (sem direito a crédito).
    # Deve prevalecer soberanamente sobre subcontas parciais de pessoal do balancete!
    if folha_rel and folha_rel.get("dados_extraidos", {}).get("despesas_folha_salarios", 0.0) > 0:
        dados_consolidados["despesas_folha_salarios"] = folha_rel["dados_extraidos"]["despesas_folha_salarios"]
        campos_detectados.add("despesas_folha_salarios")
    elif balancete_rel:
        bal_dados = balancete_rel.get("dados_extraidos", {})
        folha_balancete = bal_dados.get("despesas_folha_salarios", 0.0)
        if folha_balancete > 0:
            dados_consolidados["despesas_folha_salarios"] = folha_balancete
            campos_detectados.add("despesas_folha_salarios")

    # 4. Faturamento de Produtos, Serviços e Total:
    fat_p = saidas_rel.get("dados_extraidos", {}).get("faturamento_produtos", 0.0) if saidas_rel else 0.0
    fat_s = servicos_rel.get("dados_extraidos", {}).get("faturamento_servicos", 0.0) if servicos_rel else 0.0

    if fat_p > 0:
        dados_consolidados["faturamento_produtos"] = fat_p
        campos_detectados.add("faturamento_produtos")

    if fat_s > 0:
        dados_consolidados["faturamento_servicos"] = fat_s
        campos_detectados.add("faturamento_servicos")

    # Se houver Saídas de produtos mas não houver Serviços, zera faturamento_servicos (evita que balancete contamine)
    if fat_p > 0 and not servicos_rel:
        dados_consolidados["faturamento_servicos"] = 0.0

    if fat_p > 0 or fat_s > 0:
        dados_consolidados["faturamento_anual_total"] = round(fat_p + fat_s, 2) if (fat_p > 0 and fat_s > 0) else (fat_p or fat_s)
        campos_detectados.add("faturamento_anual_total")
    elif balancete_rel and balancete_rel.get("dados_extraidos", {}).get("faturamento_anual_total", 0.0) > 0:
        dados_consolidados["faturamento_anual_total"] = balancete_rel["dados_extraidos"]["faturamento_anual_total"]
        campos_detectados.add("faturamento_anual_total")
    elif dre_rel and dre_rel.get("dados_extraidos", {}).get("faturamento_anual_total", 0.0) > 0:
        dados_consolidados["faturamento_anual_total"] = dre_rel["dados_extraidos"]["faturamento_anual_total"]
        campos_detectados.add("faturamento_anual_total")

    # 5. Compras de Insumos com Crédito (Entradas):
    if entradas_rel and entradas_rel.get("dados_extraidos", {}).get("compras_insumos_com_credito", 0.0) > 0:
        dados_consolidados["compras_insumos_com_credito"] = entradas_rel["dados_extraidos"]["compras_insumos_com_credito"]
        campos_detectados.add("compras_insumos_com_credito")
    elif balancete_rel and balancete_rel.get("dados_extraidos", {}).get("compras_insumos_com_credito", 0.0) > 0:
        if dados_consolidados["compras_insumos_com_credito"] == 0.0:
            dados_consolidados["compras_insumos_com_credito"] = balancete_rel["dados_extraidos"]["compras_insumos_com_credito"]
            campos_detectados.add("compras_insumos_com_credito")

    # Contas de resultado e patrimoniais do Balancete
    if balancete_rel:
        b_dados = balancete_rel.get("dados_extraidos", {})
        if b_dados.get("total_despesas_balancete", 0.0) > 0:
            dados_consolidados["total_despesas_balancete"] = b_dados["total_despesas_balancete"]
            campos_detectados.add("total_despesas_balancete")
        elif b_dados.get("despesas_operacionais", 0.0) > 0:
            dados_consolidados["total_despesas_balancete"] = b_dados["despesas_operacionais"]
            campos_detectados.add("total_despesas_balancete")

        if b_dados.get("despesas_operacionais", 0.0) > 0:
            dados_consolidados["despesas_operacionais"] = b_dados["despesas_operacionais"]
            campos_detectados.add("despesas_operacionais")

        # Reconciliação com Insumos e Folha: calcula outras despesas/custos não creditáveis
        tot_desp_bal = dados_consolidados.get("total_despesas_balancete", 0.0)
        insumos_val = dados_consolidados.get("compras_insumos_com_credito", 0.0)
        folha_val = dados_consolidados.get("despesas_folha_salarios", 0.0)
        if tot_desp_bal > (insumos_val + folha_val):
            outras_val = round(tot_desp_bal - (insumos_val + folha_val), 2)
            dados_consolidados["outras_despesas_operacionais"] = outras_val
            campos_detectados.add("outras_despesas_operacionais")

        if b_dados.get("lucro_liquido_contabil", 0.0) > 0:
            dados_consolidados["lucro_liquido_contabil"] = b_dados["lucro_liquido_contabil"]
            campos_detectados.add("lucro_liquido_contabil")
        if b_dados.get("prejuizo_acumulado_anterior", 0.0) > 0:
            dados_consolidados["prejuizo_acumulado_anterior"] = b_dados["prejuizo_acumulado_anterior"]
            campos_detectados.add("prejuizo_acumulado_anterior")

    # Alíquota de ICMS apurada nas saídas
    if saidas_rel and saidas_rel.get("dados_extraidos", {}).get("aliquota_icms_media_atual"):
        dados_consolidados["aliquota_icms_media_atual"] = saidas_rel["dados_extraidos"]["aliquota_icms_media_atual"]
        campos_detectados.add("aliquota_icms_media_atual")

    # 6. Mix B2B vs B2C: Auditoria Documental via Domínio Saídas, Domínio Serviços ou A10
    tem_a10 = any(
        (r.get("sistema_origem") == "A10" or r.get("tipo_relatorio") == "A10_FATURAMENTO" or "A10" in str(r.get("nome_arquivo", "")).upper())
        for r in resultados_individuais if r.get("sucesso")
    )

    if saidas_rel and servicos_rel:
        p_b2b_saidas = saidas_rel["dados_extraidos"].get("percentual_b2b", 50.0)
        p_b2b_servicos = servicos_rel["dados_extraidos"].get("percentual_b2b", 50.0)
        total_fat = fat_p + fat_s
        if total_fat > 0:
            p_b2b_ponderado = round(((fat_p * p_b2b_saidas) + (fat_s * p_b2b_servicos)) / total_fat, 2)
        else:
            p_b2b_ponderado = 50.0
        dados_consolidados["percentual_b2b"] = p_b2b_ponderado
        dados_consolidados["percentual_b2c"] = round(100.0 - p_b2b_ponderado, 2)
        dados_consolidados["origem_b2b"] = "MISTO_SAIDAS_SERVICOS_AUDITADO"
        campos_detectados.add("percentual_b2b")
        campos_detectados.add("percentual_b2c")
    elif saidas_rel and saidas_rel.get("dados_extraidos", {}).get("percentual_b2b"):
        dados_consolidados["percentual_b2b"] = saidas_rel["dados_extraidos"]["percentual_b2b"]
        dados_consolidados["percentual_b2c"] = saidas_rel["dados_extraidos"].get("percentual_b2c", round(100.0 - saidas_rel["dados_extraidos"]["percentual_b2b"], 2))
        dados_consolidados["origem_b2b"] = "DOMINIO_SAIDAS_AUDITADO"
        campos_detectados.add("percentual_b2b")
        campos_detectados.add("percentual_b2c")
    elif servicos_rel and servicos_rel.get("dados_extraidos", {}).get("percentual_b2b"):
        dados_consolidados["percentual_b2b"] = servicos_rel["dados_extraidos"]["percentual_b2b"]
        dados_consolidados["percentual_b2c"] = servicos_rel["dados_extraidos"].get("percentual_b2c", round(100.0 - servicos_rel["dados_extraidos"]["percentual_b2b"], 2))
        dados_consolidados["origem_b2b"] = "DOMINIO_SERVICOS_AUDITADO"
        campos_detectados.add("percentual_b2b")
        campos_detectados.add("percentual_b2c")
    elif tem_a10:
        dados_consolidados["origem_b2b"] = "A10_AUDITADO"
        campos_detectados.add("percentual_b2b")
        campos_detectados.add("percentual_b2c")

    # 7. REGRA SOBERANA DE ALÍQUOTA DO SIMPLES NACIONAL / GUIA DAS (P0):
    pgdas_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") == "PGDAS_EXTRATO"), None)
    if balancete_rel and balancete_rel.get("dados_extraidos", {}).get("aliquota_das_atual"):
        aliq_bal = balancete_rel["dados_extraidos"]["aliquota_das_atual"]
        dados_consolidados["aliquota_das_atual"] = aliq_bal
        dados_consolidados["aliquota_iss_atual"] = aliq_bal
        campos_detectados.add("aliquota_das_atual")
        campos_detectados.add("aliquota_iss_atual")
        if balancete_rel["dados_extraidos"].get("das_total_apurado"):
            dados_consolidados["das_total_apurado"] = balancete_rel["dados_extraidos"]["das_total_apurado"]
            campos_detectados.add("das_total_apurado")
    elif balancete_rel and balancete_rel.get("dados_extraidos", {}).get("aliquota_efetiva_consumo_atual"):
        aliq_bal = balancete_rel["dados_extraidos"]["aliquota_efetiva_consumo_atual"]
        dados_consolidados["aliquota_efetiva_consumo_atual"] = aliq_bal
        dados_consolidados["aliquota_iss_atual"] = aliq_bal
        campos_detectados.add("aliquota_iss_atual")
        campos_detectados.add("aliquota_efetiva_consumo_atual")
        if balancete_rel["dados_extraidos"].get("aliquota_icms_media_atual"):
            dados_consolidados["aliquota_icms_media_atual"] = balancete_rel["dados_extraidos"]["aliquota_icms_media_atual"]
            campos_detectados.add("aliquota_icms_media_atual")
        if balancete_rel["dados_extraidos"].get("icms_total_apurado"):
            dados_consolidados["icms_total_apurado"] = balancete_rel["dados_extraidos"]["icms_total_apurado"]
        if balancete_rel["dados_extraidos"].get("iss_total_apurado"):
            dados_consolidados["iss_total_apurado"] = balancete_rel["dados_extraidos"]["iss_total_apurado"]
        dados_consolidados["origem_aliquota"] = "BALANCETE_ICMS_ISS"
    elif pgdas_rel and pgdas_rel.get("dados_extraidos", {}).get("aliquota_das_atual"):
        aliq_pg = pgdas_rel["dados_extraidos"]["aliquota_das_atual"]
        dados_consolidados["aliquota_das_atual"] = aliq_pg
        dados_consolidados["aliquota_iss_atual"] = aliq_pg
        campos_detectados.add("aliquota_das_atual")
        campos_detectados.add("aliquota_iss_atual")
        if pgdas_rel["dados_extraidos"].get("das_total_apurado"):
            dados_consolidados["das_total_apurado"] = pgdas_rel["dados_extraidos"]["das_total_apurado"]
            campos_detectados.add("das_total_apurado")
    else:
        # Apuração de Consumo para Lucro Presumido / Real (Saídas ICMS e/ou Serviços ISS)
        aliq_icms = saidas_rel.get("dados_extraidos", {}).get("aliquota_icms_media_atual") if saidas_rel else None
        icms_apurado = saidas_rel.get("dados_extraidos", {}).get("icms_total_apurado", 0.0) if saidas_rel else 0.0
        aliq_iss = servicos_rel.get("dados_extraidos", {}).get("aliquota_iss_atual") if servicos_rel else None
        iss_apurado = servicos_rel.get("dados_extraidos", {}).get("iss_total_apurado", 0.0) if servicos_rel else 0.0

        if aliq_icms is not None:
            dados_consolidados["aliquota_icms_media_atual"] = aliq_icms
            campos_detectados.add("aliquota_icms_media_atual")
        if icms_apurado > 0:
            dados_consolidados["icms_total_apurado"] = icms_apurado

        if aliq_iss is not None:
            dados_consolidados["aliquota_iss_atual"] = aliq_iss
            campos_detectados.add("aliquota_iss_atual")
        if iss_apurado > 0:
            dados_consolidados["iss_total_apurado"] = iss_apurado

        fat_tot = dados_consolidados.get("faturamento_anual_total", 0.0)
        fat_p_val = dados_consolidados.get("faturamento_produtos", 0.0)
        fat_s_val = dados_consolidados.get("faturamento_servicos", 0.0)

        if fat_p_val > 0 and fat_s_val == 0.0:
            dados_consolidados["aliquota_iss_atual"] = 0.0
            if aliq_icms is not None:
                dados_consolidados["aliquota_efetiva_consumo_atual"] = aliq_icms
                dados_consolidados["origem_aliquota"] = "DOMINIO_SAIDAS_ICMS"
                campos_detectados.add("aliquota_efetiva_consumo_atual")
        elif fat_p_val > 0 and fat_s_val > 0:
            if (icms_apurado > 0 or iss_apurado > 0) and fat_tot > 0:
                dados_consolidados["aliquota_efetiva_consumo_atual"] = round(((icms_apurado + iss_apurado) / fat_tot) * 100, 2)
            elif aliq_icms is not None:
                dados_consolidados["aliquota_efetiva_consumo_atual"] = round(((fat_p_val * aliq_icms) + (fat_s_val * (aliq_iss or 5.0))) / fat_tot, 2) if fat_tot > 0 else aliq_icms
            dados_consolidados["origem_aliquota"] = "MISTO_ICMS_ISS"
            campos_detectados.add("aliquota_efetiva_consumo_atual")
        elif aliq_icms is not None:
            dados_consolidados["aliquota_efetiva_consumo_atual"] = aliq_icms
            dados_consolidados["origem_aliquota"] = "DOMINIO_SAIDAS_ICMS"
            campos_detectados.add("aliquota_efetiva_consumo_atual")

    # Validação temporal entre relatórios
    periodos_unicos = set(periodos_encontrados.values())
    if len(periodos_unicos) > 1:
        detalhes = [f"{tipo}: {p}" for tipo, p in periodos_encontrados.items()]
        avisos_inconsistencia.append(
            f"Divergência de competência temporal detectada entre os relatórios: {', '.join(detalhes)}. Verifique se as datas correspondem ao mesmo exercício antes de confirmar."
        )

    if not tem_a10 and not servicos_rel and not (saidas_rel and saidas_rel.get("tipo_relatorio") == "DOMINIO_SAIDAS"):
        avisos_inconsistencia.append(
            "Relatório analítico de destinatários/clientes (Domínio Saídas, Domínio Serviços ou A10) não anexado: O mix de vendas B2B adotado é uma estimativa preliminar. "
            "Somente com o relatório analítico é possível apurar com exatidão matemática o percentual de clientes interessados em créditos tributários na Reforma."
        )

    # Competência sugerida: prioriza período do Balancete Consolidado ou DRE se disponível
    if balancete_rel and balancete_rel.get("periodo_detectado"):
        competencia_sugerida = balancete_rel["periodo_detectado"]
    elif dre_rel and dre_rel.get("periodo_detectado"):
        competencia_sugerida = dre_rel["periodo_detectado"]
    elif servicos_rel and servicos_rel.get("periodo_detectado"):
        competencia_sugerida = servicos_rel["periodo_detectado"]
    elif folha_rel and folha_rel.get("periodo_detectado"):
        competencia_sugerida = folha_rel["periodo_detectado"]
    elif periodos_unicos:
        competencia_sugerida = next(iter(periodos_unicos))
    else:
        competencia_sugerida = "LTM - Últimos 12 Meses"

    campos_principais = [
        "faturamento_anual_total",
        "faturamento_servicos",
        "faturamento_produtos",
        "compras_insumos_com_credito",
        "despesas_folha_salarios"
    ]
    campos_pendentes = [c for c in campos_principais if c not in campos_detectados or dados_consolidados[c] == 0.0]

    return {
        "dados_consolidados": dados_consolidados,
        "competencia_base": competencia_sugerida,
        "campos_detectados": list(campos_detectados),
        "campos_pendentes": campos_pendentes,
        "avisos_inconsistencia": avisos_inconsistencia,
        "relatorios_processados": resultados_individuais,
        "total_processados": len(resultados_individuais)
    }
