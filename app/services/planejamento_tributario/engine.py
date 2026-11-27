"""
Motor Principal de Comparativo Tributário:
Simples Nacional, Lucro Presumido, Lucro Real Macro e Análise Evolutiva de Dois Anos (Reforma Tributária).
"""
from typing import Dict, Any, List, Optional
from .types import (
    DadosPlanejamentoInput,
    CenarioTributarioResult,
    RelatorioComparativoResult,
    RelatorioComparativoEvolutivoResult,
    SubmodalidadeRealResult
)
from .lucro_real_submodalidades import LucroRealSubmodalidadesEngine


from .constants import TABELAS_SIMPLES, LIMITE_SIMPLES, LIMITE_PRESUMIDO, format_moeda_br


class PlanejamentoTributarioEngine:
    """Motor de cálculo e comparação de regimes tributários com transição da Reforma Tributária."""

    TABELAS_SIMPLES = TABELAS_SIMPLES
    LIMITE_SIMPLES = LIMITE_SIMPLES
    LIMITE_PRESUMIDO = LIMITE_PRESUMIDO

    @classmethod
    def calcular_fator_r(cls, folha_anual: float, receita_anual: float) -> float:
        if receita_anual <= 0:
            return 0.0
        return round(folha_anual / receita_anual, 4)

    @classmethod
    def calcular_aliquota_efetiva_simples(cls, anexo: str, rbt12: float) -> float:
        if rbt12 <= 0:
            return 0.0
        tabela = cls.TABELAS_SIMPLES.get(anexo, cls.TABELAS_SIMPLES["ANEXO_III"])
        for teto, aliq_nom, deducao in tabela:
            if rbt12 <= teto:
                aliq_efetiva = ((rbt12 * aliq_nom) - deducao) / rbt12
                return max(round(aliq_efetiva, 4), 0.0)
        ultima_faixa = tabela[-1]
        aliq_efetiva = ((rbt12 * ultima_faixa[1]) - ultima_faixa[2]) / rbt12
        return max(round(aliq_efetiva, 4), 0.0)

    @classmethod
    def calcular_simples_nacional(cls, dados: DadosPlanejamentoInput, ano_vigencia: Optional[int] = None) -> CenarioTributarioResult:
        ano = ano_vigencia or dados.ano_vigencia
        rec = dados.receita_bruta_anual
        if rec > cls.LIMITE_SIMPLES:
            return CenarioTributarioResult(
                regime="SIMPLES NACIONAL",
                elegivel=False,
                motivo_inelegibilidade=f"Faturamento de {format_moeda_br(rec)} excede o teto legal de R$ 4.800.000,00/ano.",
                faturamento_base=rec,
                ano_vigencia=ano
            )

        fator_r = cls.calcular_fator_r(dados.despesas_pessoal_anual, rec)
        anexo = "ANEXO_III"
        cpp_extra = 0.0

        if dados.tipo_atividade == "COMERCIO":
            anexo = "ANEXO_I"
        elif dados.tipo_atividade == "INDUSTRIA":
            anexo = "ANEXO_II"
        elif dados.tipo_atividade == "SERVICOS_ANEXO_IV":
            anexo = "ANEXO_IV"
            cpp_extra = round(dados.despesas_pessoal_anual * dados.aliquota_cpp_patronal, 2)
        elif dados.tipo_atividade == "SERVICOS_INTELECTUAIS":
            anexo = "ANEXO_III" if fator_r >= 0.28 else "ANEXO_V"

        aliq_efetiva = cls.calcular_aliquota_efetiva_simples(anexo, rec)
        das = round(rec * aliq_efetiva, 2)
        total = round(das + cpp_extra, 2)
        aliq_final = round(total / rec, 4) if rec > 0 else 0.0

        return CenarioTributarioResult(
            regime="SIMPLES NACIONAL",
            elegivel=True,
            faturamento_base=rec,
            tributos_sobre_faturamento=das,
            irpj=0.0,
            csll=0.0,
            inss_patronal_folha=cpp_extra,
            total_tributos=total,
            aliquota_efetiva=aliq_final,
            ano_vigencia=ano,
            detalhes={
                "anexo_enquadrado": anexo,
                "fator_r_apurado": fator_r,
                "aliquota_efetiva_das": aliq_efetiva,
                "cpp_destacado": cpp_extra > 0,
                "regra_reforma": "Guia única DAS com parcelas CBS/IBS unificadas (EC 132/2023)."
            }
        )

    @classmethod
    def calcular_lucro_presumido(cls, dados: DadosPlanejamentoInput, ano_vigencia: Optional[int] = None) -> CenarioTributarioResult:
        ano = ano_vigencia or dados.ano_vigencia
        rec = dados.receita_bruta_anual
        if rec > cls.LIMITE_PRESUMIDO:
            return CenarioTributarioResult(
                regime="LUCRO PRESUMIDO",
                elegivel=False,
                motivo_inelegibilidade="Faturamento excede o teto de R$ 78.000.000,00/ano.",
                faturamento_base=rec,
                ano_vigencia=ano
            )

        # Regras de tributos sobre consumo conforme ano da Reforma Tributária
        if ano >= 2027:
            # 2027+: PIS e COFINS extintos. Vigência da CBS plena (8.80% padrão ou redutores setoriais)
            aliq_cbs = 0.088
            if dados.tipo_atividade == "SERVICOS_INTELECTUAIS":
                aliq_cbs = 0.088 * 0.70  # Redução de 30% para profissões regulamentadas (6,16%)
            consumo_federal = round(rec * aliq_cbs, 2)
            nome_federal = "CBS (Reforma)"
            detalhe_pis_cof = f"PIS/COFINS Extintos. CBS Plena {round(aliq_cbs * 100, 2)}%"
        else:
            # 2026: PIS (0.65%) + COFINS (3.00%) cumulativos
            consumo_federal = round(rec * 0.0365, 2)
            nome_federal = "PIS/COFINS"
            detalhe_pis_cof = "PIS (0,65%) + COFINS (3,00%) Cumulativos"

        # Tributo local (ISS/ICMS com eventual redução a partir de 2029)
        fator_local = 1.0
        if ano == 2029:
            fator_local = 0.90
        elif ano == 2030:
            fator_local = 0.80

        if dados.tipo_atividade in ("COMERCIO", "INDUSTRIA"):
            presuncao_irpj = 0.08
            presuncao_csll = 0.12
            tributo_local = round(rec * dados.aliquota_icms_efetiva * fator_local, 2)
            nome_local = "ICMS" if ano < 2029 else f"ICMS ({int(fator_local*100)}%) + IBS (10%)"
        else:
            presuncao_irpj = 0.32
            presuncao_csll = 0.32
            tributo_local = round(rec * dados.aliquota_iss * fator_local, 2)
            nome_local = "ISS" if ano < 2029 else f"ISS ({int(fator_local*100)}%) + IBS (10%)"

        base_irpj = rec * presuncao_irpj
        irpj_basico = base_irpj * 0.15
        adicional_irpj = max(0.0, (base_irpj - 240_000.0) * 0.10)
        irpj_total = round(irpj_basico + adicional_irpj, 2)

        base_csll = rec * presuncao_csll
        csll_total = round(base_csll * 0.09, 2)
        cpp_folha = round(dados.despesas_pessoal_anual * dados.aliquota_cpp_patronal, 2)

        faturamento_tributos = round(consumo_federal + tributo_local, 2)
        total = round(faturamento_tributos + irpj_total + csll_total + cpp_folha, 2)
        aliq_efetiva = round(total / rec, 4) if rec > 0 else 0.0

        return CenarioTributarioResult(
            regime="LUCRO PRESUMIDO",
            elegivel=True,
            faturamento_base=rec,
            tributos_sobre_faturamento=faturamento_tributos,
            irpj=irpj_total,
            csll=csll_total,
            inss_patronal_folha=cpp_folha,
            total_tributos=total,
            aliquota_efetiva=aliq_efetiva,
            ano_vigencia=ano,
            detalhes={
                "tributo_federal_consumo": consumo_federal,
                "tributo_federal_nome": nome_federal,
                "detalhe_consumo": detalhe_pis_cof,
                "tributo_local_nome": nome_local,
                "tributo_local_valor": tributo_local,
                "presuncao_irpj": presuncao_irpj,
                "presuncao_csll": presuncao_csll,
                "adicional_irpj": round(adicional_irpj, 2)
            }
        )

    @classmethod
    def calcular_lucro_real(cls, dados: DadosPlanejamentoInput, ano_vigencia: Optional[int] = None) -> CenarioTributarioResult:
        ano = ano_vigencia or dados.ano_vigencia
        rec = dados.receita_bruta_anual
        base_creditos = dados.cmv_csp_anual + (dados.despesas_operacionais_anual * 0.50)

        if ano >= 2027:
            # 2027+: CBS não-cumulativa plena (8.80% padrão ou redutores setoriais)
            aliq_cbs = 0.088
            if dados.tipo_atividade == "SERVICOS_INTELECTUAIS":
                aliq_cbs = 0.088 * 0.70  # Redução de 30% para profissões regulamentadas (6,16%)
            debito_consumo = rec * aliq_cbs
            credito_consumo = min(base_creditos * aliq_cbs, debito_consumo)
            consumo_liquido = round(max(0.0, debito_consumo - credito_consumo), 2)
            nome_federal = "CBS Líquida (Reforma)"
            detalhe_consumo = f"CBS Não-cumulativa ({round(aliq_cbs * 100, 2)}%) com créditos de insumos"
        else:
            # 2026: PIS/COFINS (9.25%)
            debito_consumo = rec * 0.0925
            credito_consumo = min(base_creditos * 0.0925, debito_consumo)
            consumo_liquido = round(max(0.0, debito_consumo - credito_consumo), 2)
            nome_federal = "PIS/COFINS Líquido"
            detalhe_consumo = "PIS/COFINS Não-cumulativo (9,25%) com créditos de insumos"

        fator_local = 1.0
        if ano == 2029:
            fator_local = 0.90
        elif ano == 2030:
            fator_local = 0.80

        if dados.tipo_atividade in ("COMERCIO", "INDUSTRIA"):
            tributo_local = round(rec * dados.aliquota_icms_efetiva * fator_local, 2)
            nome_local = "ICMS" if ano < 2029 else f"ICMS ({int(fator_local*100)}%) + IBS (10%)"
        else:
            tributo_local = round(rec * dados.aliquota_iss * fator_local, 2)
            nome_local = "ISS" if ano < 2029 else f"ISS ({int(fator_local*100)}%) + IBS (10%)"

        if dados.lucro_liquido_contabil is not None:
            lucro_apurado = max(0.0, dados.lucro_liquido_contabil)
        else:
            despesas_totais = dados.cmv_csp_anual + dados.despesas_pessoal_anual + dados.despesas_operacionais_anual
            lucro_apurado = max(0.0, rec - despesas_totais)

        # Compensação de Prejuízos Fiscais Anteriores (Lei 8.981/95 art. 42 e Lei 9.065/95 art. 15 - Trava dos 30%)
        prejuizo_acumulado_inicial = max(0.0, float(getattr(dados, "prejuizo_acumulado_anterior", 0.0) or 0.0))
        limite_compensacao_30 = round(lucro_apurado * 0.30, 2)
        compensacao_prejuizo = min(prejuizo_acumulado_inicial, limite_compensacao_30) if lucro_apurado > 0 else 0.0
        lucro_tributavel = max(0.0, round(lucro_apurado - compensacao_prejuizo, 2))
        saldo_prejuizo_remanescente = max(0.0, round(prejuizo_acumulado_inicial - compensacao_prejuizo, 2))

        irpj_basico = lucro_tributavel * 0.15
        adicional_irpj = max(0.0, (lucro_tributavel - 240_000.0) * 0.10)
        irpj_total = round(irpj_basico + adicional_irpj, 2)
        csll_total = round(lucro_tributavel * 0.09, 2)
        cpp_folha = round(dados.despesas_pessoal_anual * dados.aliquota_cpp_patronal, 2)

        # Economia tributária gerada pela compensação do prejuízo fiscal (IRPJ 15% ou 25% + CSLL 9%)
        aliq_economia_prejuizo = 0.34 if (lucro_apurado > 240_000.0 and lucro_tributavel >= 240_000.0) else 0.24
        economia_compensacao_prejuizo = round(compensacao_prejuizo * aliq_economia_prejuizo, 2)

        faturamento_tributos = round(consumo_liquido + tributo_local, 2)
        total = round(faturamento_tributos + irpj_total + csll_total + cpp_folha, 2)
        aliq_efetiva = round(total / rec, 4) if rec > 0 else 0.0

        return CenarioTributarioResult(
            regime="LUCRO REAL",
            elegivel=True,
            faturamento_base=rec,
            tributos_sobre_faturamento=faturamento_tributos,
            irpj=irpj_total,
            csll=csll_total,
            inss_patronal_folha=cpp_folha,
            total_tributos=total,
            aliquota_efetiva=aliq_efetiva,
            ano_vigencia=ano,
            detalhes={
                "tributo_federal_consumo": consumo_liquido,
                "tributo_federal_nome": nome_federal,
                "detalhe_consumo": detalhe_consumo,
                "creditos_aproveitados": round(credito_consumo, 2),
                "tributo_local_nome": nome_local,
                "tributo_local_valor": tributo_local,
                "lucro_apurado_antes_compensacao": round(lucro_apurado, 2),
                "lucro_tributavel_apurado": round(lucro_tributavel, 2),
                "prejuizo_acumulado_inicial": round(prejuizo_acumulado_inicial, 2),
                "limite_trava_30_pct": round(limite_compensacao_30, 2),
                "prejuizo_compensado": round(compensacao_prejuizo, 2),
                "saldo_prejuizo_remanescente": round(saldo_prejuizo_remanescente, 2),
                "economia_compensacao_prejuizo": round(economia_compensacao_prejuizo, 2),
                "adicional_irpj": round(adicional_irpj, 2)
            }
        )

    @classmethod
    def gerar_relatorio_comparativo(
        cls,
        dados: DadosPlanejamentoInput,
        ano_vigencia: Optional[int] = None
    ) -> RelatorioComparativoResult:
        ano = ano_vigencia or dados.ano_vigencia
        cenario_simples = cls.calcular_simples_nacional(dados, ano_vigencia=ano)
        cenario_presumido = cls.calcular_lucro_presumido(dados, ano_vigencia=ano)
        cenario_real = cls.calcular_lucro_real(dados, ano_vigencia=ano)

        cenarios = {
            "SIMPLES_NACIONAL": cenario_simples,
            "LUCRO_PRESUMIDO": cenario_presumido,
            "LUCRO_REAL": cenario_real
        }

        elegiveis = [c for c in cenarios.values() if c.elegivel]
        elegiveis.sort(key=lambda x: x.total_tributos)

        regime_recomendado = elegiveis[0].regime if elegiveis else "NENHUM"
        menor_custo = elegiveis[0].total_tributos if elegiveis else 0.0

        custo_referencia = None
        if dados.tributos_pagos_atual and dados.tributos_pagos_atual > 0:
            custo_referencia = dados.tributos_pagos_atual
        elif dados.regime_atual:
            regime_upper = dados.regime_atual.upper()
            for c in elegiveis:
                if regime_upper in c.regime:
                    custo_referencia = c.total_tributos
                    break

        if custo_referencia is None and len(elegiveis) > 1:
            custo_referencia = elegiveis[-1].total_tributos
        elif custo_referencia is None:
            custo_referencia = menor_custo

        economia_anual = max(0.0, round(custo_referencia - menor_custo, 2))
        pct_economia = round((economia_anual / custo_referencia) * 100, 2) if custo_referencia > 0 else 0.0

        fator_r = cls.calcular_fator_r(dados.despesas_pessoal_anual, dados.receita_bruta_anual)
        simples_elegivel = cenarios.get("SIMPLES_NACIONAL").elegivel if "SIMPLES_NACIONAL" in cenarios else True
        diagnostico_fator_r = cls._avaliar_fator_r(dados, fator_r, simples_elegivel=simples_elegivel)
        alerta = cls._gerar_alerta_estrategico(dados, regime_recomendado, economia_anual, diagnostico_fator_r, ano)

        solicitar_trimestrais = False
        orientacao_trimestrais = None
        submodalidade_res = None

        if regime_recomendado == "LUCRO REAL":
            if dados.balancetes_trimestrais and len(dados.balancetes_trimestrais) >= 2:
                submodalidade_res = LucroRealSubmodalidadesEngine.analisar(
                    trimestres=dados.balancetes_trimestrais,
                    tipo_atividade=dados.tipo_atividade,
                    aliquota_iss=dados.aliquota_iss,
                    aliquota_icms_efetiva=dados.aliquota_icms_efetiva,
                    aliquota_cpp_patronal=dados.aliquota_cpp_patronal
                )
            else:
                solicitar_trimestrais = True
                orientacao_trimestrais = (
                    f"O Lucro Real foi o regime mais econômico para {ano}. "
                    "Para determinar com precisão se a melhor submodalidade é o 'Trimestral' ou 'Anual por Estimativa' "
                    "(avaliando oscilações e impacto da trava dos 30% s/ prejuízos), informe os balancetes trimestrais."
                )

        return RelatorioComparativoResult(
            cenarios=cenarios,
            regime_recomendado=regime_recomendado,
            economia_anual_estimada=economia_anual,
            percentual_economia=pct_economia,
            fator_r=fator_r,
            diagnostico_fator_r=diagnostico_fator_r,
            alerta_estrategico=alerta,
            ano_vigencia=ano,
            solicitar_balancetes_trimestrais=solicitar_trimestrais,
            orientacao_balancetes_trimestrais=orientacao_trimestrais,
            submodalidade_lucro_real=submodalidade_res
        )

    @classmethod
    def gerar_comparativo_dois_anos(
        cls,
        dados: DadosPlanejamentoInput,
        ano_atual: int = 2026,
        ano_seguinte: int = 2027,
        crescimento_receita_pct: float = 0.0
    ) -> RelatorioComparativoEvolutivoResult:
        """
        Gera dois quadros simultâneos:
        Quadro 1: Ano Atual com as regras tributárias daquele ano.
        Quadro 2: Ano Seguinte Simulado com avanço da Reforma Tributária e crescimento estimado.
        """
        # 1. Apuração Ano Atual
        quadro_atual = cls.gerar_relatorio_comparativo(dados, ano_vigencia=ano_atual)

        # 2. Projeção Ano Seguinte
        fator_crescimento = 1.0 + (crescimento_receita_pct / 100.0)
        rec_proj = round(dados.receita_bruta_anual * fator_crescimento, 2)
        folha_proj = round(dados.despesas_pessoal_anual * fator_crescimento, 2)
        cmv_proj = round(dados.cmv_csp_anual * fator_crescimento, 2)
        desp_proj = round(dados.despesas_operacionais_anual * fator_crescimento, 2)
        lucro_proj = round(dados.lucro_liquido_contabil * fator_crescimento, 2) if dados.lucro_liquido_contabil is not None else None

        # Saldo remanescente de prejuízos fiscais apurado no Lucro Real do ano atual
        saldo_remanescente_prejuizo = 0.0
        cenario_real_atual = quadro_atual.cenarios.get("LUCRO_REAL")
        if cenario_real_atual and cenario_real_atual.detalhes:
            saldo_remanescente_prejuizo = float(cenario_real_atual.detalhes.get("saldo_prejuizo_remanescente", 0.0) or 0.0)

        dados_seguinte = DadosPlanejamentoInput(
            receita_bruta_anual=rec_proj,
            despesas_pessoal_anual=folha_proj,
            cmv_csp_anual=cmv_proj,
            despesas_operacionais_anual=desp_proj,
            lucro_liquido_contabil=lucro_proj,
            tipo_atividade=dados.tipo_atividade,
            aliquota_iss=dados.aliquota_iss,
            aliquota_icms_efetiva=dados.aliquota_icms_efetiva,
            aliquota_cpp_patronal=dados.aliquota_cpp_patronal,
            ano_vigencia=ano_seguinte,
            prejuizo_acumulado_anterior=saldo_remanescente_prejuizo,
            regime_atual=dados.regime_atual,
            tributos_pagos_atual=dados.tributos_pagos_atual
        )
        quadro_seguinte = cls.gerar_relatorio_comparativo(dados_seguinte, ano_vigencia=ano_seguinte)

        # 3. Análise de Ponto de Inflexão / Virada de Regime
        reg_atual = quadro_atual.regime_recomendado
        reg_seg = quadro_seguinte.regime_recomendado
        virada = (reg_atual != reg_seg)
        diff_economia = round(abs(quadro_atual.economia_anual_estimada - quadro_seguinte.economia_anual_estimada), 2)

        if virada:
            diagnostico = (
                f"⚠️ Ponto de Inflexão Tributário Detectado: Em {ano_atual}, o regime mais vantajoso é o {reg_atual}. "
                f"Contudo, em {ano_seguinte} (com o cronograma da Reforma Tributária e crescimento de {crescimento_receita_pct}%), "
                f"o {reg_seg} passa a ser mais econômico, gerando economia projetada de {format_moeda_br(quadro_seguinte.economia_anual_estimada)}/ano. "
                f"Planeje a migração com antecedência!"
            )
        else:
            eco_msg = f" (economia projetada de {format_moeda_br(quadro_seguinte.economia_anual_estimada)}/ano em {ano_seguinte})" if quadro_seguinte.economia_anual_estimada > 0 else ""
            diagnostico = (
                f"✅ Manutenção Estratégica Confirmada: O regime {reg_atual} se mantém como a opção mais econômica "
                f"tanto em {ano_atual} quanto em {ano_seguinte}{eco_msg}."
            )

        return RelatorioComparativoEvolutivoResult(
            ano_atual=ano_atual,
            ano_seguinte=ano_seguinte,
            crescimento_receita_pct=crescimento_receita_pct,
            quadro_ano_atual=quadro_atual,
            quadro_ano_seguinte=quadro_seguinte,
            houve_virada_regime=virada,
            regime_atual_vencedor=reg_atual,
            regime_seguinte_vencedor=reg_seg,
            diferenca_economia_evolucao=diff_economia,
            diagnostico_transicao=diagnostico
        )

    @classmethod
    def _avaliar_fator_r(cls, dados: DadosPlanejamentoInput, fator_r: float, simples_elegivel: bool = True) -> Dict[str, Any]:
        rec = dados.receita_bruta_anual
        folha = dados.despesas_pessoal_anual
        meta_28 = round(rec * 0.28, 2)

        if not simples_elegivel or rec > cls.LIMITE_SIMPLES:
            return {
                "aplicavel": False,
                "enquadrado_anexo_iii": False,
                "fator_r_pct": round(fator_r * 100, 2),
                "folha_atual": folha,
                "folha_minima_necessaria": meta_28,
                "aumento_necessario_anual": 0.0,
                "aumento_necessario_mensal": 0.0,
                "orientacao": "Fator R inaplicável: empresa excede o teto legal de faturamento do Simples Nacional."
            }

        if fator_r >= 0.28:
            return {
                "aplicavel": True,
                "enquadrado_anexo_iii": True,
                "fator_r_pct": round(fator_r * 100, 2),
                "folha_atual": folha,
                "folha_minima_necessaria": meta_28,
                "margem_seguranca_anual": round(folha - meta_28, 2),
                "orientacao": "Empresa enquadrada no Anexo III (alíquotas reduzidas). Margem de segurança positiva."
            }
        gap_mensal = round((meta_28 - folha) / 12, 2)
        return {
            "aplicavel": True,
            "enquadrado_anexo_iii": False,
            "fator_r_pct": round(fator_r * 100, 2),
            "folha_atual": folha,
            "folha_minima_necessaria": meta_28,
            "aumento_necessario_anual": round(meta_28 - folha, 2),
            "aumento_necessario_mensal": gap_mensal,
            "orientacao": f"Fator R em {round(fator_r * 100, 1)}%. Aumentar pró-labore em {format_moeda_br(gap_mensal)}/mês enquadra a empresa no Anexo III."
        }

    @staticmethod
    def _gerar_alerta_estrategico(
        dados: DadosPlanejamentoInput,
        regime_rec: str,
        economia: float,
        diag_fator_r: Dict[str, Any],
        ano_vigencia: int
    ) -> str:
        if economia > 0:
            alerta = f"Para {ano_vigencia}, a melhor opção é o {regime_rec} (economia de {format_moeda_br(economia)}/ano)."
        else:
            alerta = f"Para {ano_vigencia}, a empresa já se encontra no regime de menor custo ({regime_rec})."

        if dados.tipo_atividade == "SERVICOS_INTELECTUAIS" and diag_fator_r.get("aplicavel", True) and not diag_fator_r.get("enquadrado_anexo_iii", False):
            alerta += f" Estratégia Fator R: {diag_fator_r['orientacao']}"
        return alerta

