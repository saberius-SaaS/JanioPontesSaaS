"""
Motor Principal de Comparativo Tributário:
Simples Nacional, Lucro Presumido, Lucro Real Macro e Gestão de Etapas de Diagnóstico.
"""
from typing import Dict, Any, List, Optional
from .types import (
    DadosPlanejamentoInput,
    CenarioTributarioResult,
    RelatorioComparativoResult,
    SubmodalidadeRealResult
)
from .lucro_real_submodalidades import LucroRealSubmodalidadesEngine


class PlanejamentoTributarioEngine:
    """Motor de cálculo e comparação de regimes tributários."""

    TABELAS_SIMPLES = {
        "ANEXO_I": [
            (180_000.0, 0.0400, 0.0),
            (360_000.0, 0.0730, 5_940.0),
            (720_000.0, 0.0950, 13_860.0),
            (1_800_000.0, 0.1070, 22_500.0),
            (3_600_000.0, 0.1430, 87_300.0),
            (4_800_000.0, 0.1900, 378_000.0),
        ],
        "ANEXO_II": [
            (180_000.0, 0.0450, 0.0),
            (360_000.0, 0.0780, 5_940.0),
            (720_000.0, 0.1000, 13_860.0),
            (1_800_000.0, 0.1120, 22_500.0),
            (3_600_000.0, 0.1470, 85_500.0),
            (4_800_000.0, 0.3000, 720_000.0),
        ],
        "ANEXO_III": [
            (180_000.0, 0.0600, 0.0),
            (360_000.0, 0.1120, 9_360.0),
            (720_000.0, 0.1350, 17_640.0),
            (1_800_000.0, 0.1600, 35_640.0),
            (3_600_000.0, 0.2100, 125_640.0),
            (4_800_000.0, 0.3300, 648_000.0),
        ],
        "ANEXO_IV": [
            (180_000.0, 0.0450, 0.0),
            (360_000.0, 0.0900, 8_100.0),
            (720_000.0, 0.1020, 12_420.0),
            (1_800_000.0, 0.1400, 39_780.0),
            (3_600_000.0, 0.2200, 183_780.0),
            (4_800_000.0, 0.3300, 820_800.0),
        ],
        "ANEXO_V": [
            (180_000.0, 0.1550, 0.0),
            (360_000.0, 0.1800, 4_500.0),
            (720_000.0, 0.1950, 9_900.0),
            (1_800_000.0, 0.2050, 17_100.0),
            (3_600_000.0, 0.2300, 62_100.0),
            (4_800_000.0, 0.3050, 540_000.0),
        ],
    }

    LIMITE_SIMPLES = 4_800_000.0
    LIMITE_PRESUMIDO = 78_000_000.0

    @classmethod
    def calcular_fator_r(cls, folha_anual: float, receita_anual: float) -> float:
        """Calcula o Fator R (Folha de Salários / Receita Bruta Total)."""
        if receita_anual <= 0:
            return 0.0
        return round(folha_anual / receita_anual, 4)

    @classmethod
    def calcular_aliquota_efetiva_simples(cls, anexo: str, rbt12: float) -> float:
        """Calcula a alíquota efetiva do Simples Nacional conforme fórmula da LC 123/2006."""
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
    def calcular_simples_nacional(cls, dados: DadosPlanejamentoInput) -> CenarioTributarioResult:
        """Calcula o cenário do Simples Nacional considerando Anexos I a V e Fator R."""
        rec = dados.receita_bruta_anual
        if rec > cls.LIMITE_SIMPLES:
            return CenarioTributarioResult(
                regime="SIMPLES NACIONAL",
                elegivel=False,
                motivo_inelegibilidade=f"Faturamento de R$ {rec:,.2f} excede o teto legal de R$ 4.800.000,00/ano.",
                faturamento_base=rec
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
            detalhes={
                "anexo_enquadrado": anexo,
                "fator_r_apurado": fator_r,
                "aliquota_efetiva_das": aliq_efetiva,
                "cpp_destacado": cpp_extra > 0
            }
        )

    @classmethod
    def calcular_lucro_presumido(cls, dados: DadosPlanejamentoInput) -> CenarioTributarioResult:
        """Calcula o cenário do Lucro Presumido."""
        rec = dados.receita_bruta_anual
        if rec > cls.LIMITE_PRESUMIDO:
            return CenarioTributarioResult(
                regime="LUCRO PRESUMIDO",
                elegivel=False,
                motivo_inelegibilidade=f"Faturamento excede o teto de R$ 78.000.000,00/ano.",
                faturamento_base=rec
            )

        pis = round(rec * 0.0065, 2)
        cofins = round(rec * 0.0300, 2)

        if dados.tipo_atividade in ("COMERCIO", "INDUSTRIA"):
            presuncao_irpj = 0.08
            presuncao_csll = 0.12
            tributo_local = round(rec * dados.aliquota_icms_efetiva, 2)
            nome_local = "ICMS"
        else:
            presuncao_irpj = 0.32
            presuncao_csll = 0.32
            tributo_local = round(rec * dados.aliquota_iss, 2)
            nome_local = "ISS"

        base_irpj = rec * presuncao_irpj
        irpj_basico = base_irpj * 0.15
        adicional_irpj = max(0.0, (base_irpj - 240_000.0) * 0.10)
        irpj_total = round(irpj_basico + adicional_irpj, 2)

        base_csll = rec * presuncao_csll
        csll_total = round(base_csll * 0.09, 2)
        cpp_folha = round(dados.despesas_pessoal_anual * dados.aliquota_cpp_patronal, 2)

        faturamento_tributos = round(pis + cofins + tributo_local, 2)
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
            detalhes={
                "pis": pis,
                "cofins": cofins,
                "tributo_local_nome": nome_local,
                "tributo_local_valor": tributo_local,
                "presuncao_irpj": presuncao_irpj,
                "presuncao_csll": presuncao_csll,
                "adicional_irpj": round(adicional_irpj, 2)
            }
        )

    @classmethod
    def calcular_lucro_real(cls, dados: DadosPlanejamentoInput) -> CenarioTributarioResult:
        """Calcula o cenário do Lucro Real Macro com base no balancete anual consolidado."""
        rec = dados.receita_bruta_anual
        base_creditos = dados.cmv_csp_anual + (dados.despesas_operacionais_anual * 0.50)
        debito_pis_cofins = rec * 0.0925
        credito_pis_cofins = min(base_creditos * 0.0925, debito_pis_cofins)
        pis_cofins_liquido = round(max(0.0, debito_pis_cofins - credito_pis_cofins), 2)

        if dados.tipo_atividade in ("COMERCIO", "INDUSTRIA"):
            tributo_local = round(rec * dados.aliquota_icms_efetiva, 2)
            nome_local = "ICMS"
        else:
            tributo_local = round(rec * dados.aliquota_iss, 2)
            nome_local = "ISS"

        if dados.lucro_liquido_contabil is not None:
            lucro_tributavel = max(0.0, dados.lucro_liquido_contabil)
        else:
            despesas_totais = dados.cmv_csp_anual + dados.despesas_pessoal_anual + dados.despesas_operacionais_anual
            lucro_tributavel = max(0.0, rec - despesas_totais)

        irpj_basico = lucro_tributavel * 0.15
        adicional_irpj = max(0.0, (lucro_tributavel - 240_000.0) * 0.10)
        irpj_total = round(irpj_basico + adicional_irpj, 2)
        csll_total = round(lucro_tributavel * 0.09, 2)
        cpp_folha = round(dados.despesas_pessoal_anual * dados.aliquota_cpp_patronal, 2)

        faturamento_tributos = round(pis_cofins_liquido + tributo_local, 2)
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
            detalhes={
                "pis_cofins_liquido": pis_cofins_liquido,
                "creditos_pis_cofins_aproveitados": round(credito_pis_cofins, 2),
                "tributo_local_nome": nome_local,
                "tributo_local_valor": tributo_local,
                "lucro_tributavel_apurado": round(lucro_tributavel, 2),
                "adicional_irpj": round(adicional_irpj, 2)
            }
        )

    @classmethod
    def gerar_relatorio_comparativo(cls, dados: DadosPlanejamentoInput) -> RelatorioComparativoResult:
        """Gera o relatório comparativo e administra o fluxo progressivo em duas etapas."""
        cenario_simples = cls.calcular_simples_nacional(dados)
        cenario_presumido = cls.calcular_lucro_presumido(dados)
        cenario_real = cls.calcular_lucro_real(dados)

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
        diagnostico_fator_r = cls._avaliar_fator_r(dados, fator_r)
        alerta = cls._gerar_alerta_estrategico(dados, regime_recomendado, economia_anual, diagnostico_fator_r)

        # FLUXO PROGRESSIVO: Se o Lucro Real for o vencedor (ou estiver muito vantajoso)
        solicitar_trimestrais = False
        orientacao_trimestrais = None
        submodalidade_res = None

        if regime_recomendado == "LUCRO REAL":
            if dados.balancetes_trimestrais and len(dados.balancetes_trimestrais) >= 2:
                # Se os balancetes trimestrais foram fornecidos, executa o cálculo de submodalidades
                submodalidade_res = LucroRealSubmodalidadesEngine.analisar(
                    trimestres=dados.balancetes_trimestrais,
                    tipo_atividade=dados.tipo_atividade,
                    aliquota_iss=dados.aliquota_iss,
                    aliquota_icms_efetiva=dados.aliquota_icms_efetiva,
                    aliquota_cpp_patronal=dados.aliquota_cpp_patronal
                )
            else:
                # Solicita sob demanda ao Admin
                solicitar_trimestrais = True
                orientacao_trimestrais = (
                    "O Lucro Real foi identificado como o regime mais econômico. "
                    "Para determinar com precisão se a melhor submodalidade é o 'Trimestral' ou 'Anual por Estimativa' "
                    "(avaliando oscilações e impacto da trava dos 30% s/ prejuízos), poste os balancetes trimestrais."
                )

        return RelatorioComparativoResult(
            cenarios=cenarios,
            regime_recomendado=regime_recomendado,
            economia_anual_estimada=economia_anual,
            percentual_economia=pct_economia,
            fator_r=fator_r,
            diagnostico_fator_r=diagnostico_fator_r,
            alerta_estrategico=alerta,
            solicitar_balancetes_trimestrais=solicitar_trimestrais,
            orientacao_balancetes_trimestrais=orientacao_trimestrais,
            submodalidade_lucro_real=submodalidade_res
        )

    @staticmethod
    def _avaliar_fator_r(dados: DadosPlanejamentoInput, fator_r: float) -> Dict[str, Any]:
        rec = dados.receita_bruta_anual
        folha = dados.despesas_pessoal_anual
        meta_28 = round(rec * 0.28, 2)

        if fator_r >= 0.28:
            return {
                "enquadrado_anexo_iii": True,
                "fator_r_pct": round(fator_r * 100, 2),
                "folha_atual": folha,
                "folha_minima_necessaria": meta_28,
                "margem_seguranca_anual": round(folha - meta_28, 2),
                "orientacao": "Empresa enquadrada no Anexo III (alíquotas reduzidas). Margem de segurança positiva."
            }
        gap_mensal = round((meta_28 - folha) / 12, 2)
        return {
            "enquadrado_anexo_iii": False,
            "fator_r_pct": round(fator_r * 100, 2),
            "folha_atual": folha,
            "folha_minima_necessaria": meta_28,
            "aumento_necessario_anual": round(meta_28 - folha, 2),
            "aumento_necessario_mensal": gap_mensal,
            "orientacao": f"Fator R em {round(fator_r * 100, 1)}%. Aumentar pró-labore em R$ {gap_mensal:,.2f}/mês enquadra a empresa no Anexo III."
        }

    @staticmethod
    def _gerar_alerta_estrategico(
        dados: DadosPlanejamentoInput,
        regime_rec: str,
        economia: float,
        diag_fator_r: Dict[str, Any]
    ) -> str:
        if economia > 0:
            alerta = f"Recomendação de migração/manutenção no {regime_rec} com economia projetada de R$ {economia:,.2f}/ano."
        else:
            alerta = f"A empresa já se encontra no regime tributário de menor custo ({regime_rec})."

        if dados.tipo_atividade == "SERVICOS_INTELECTUAIS" and not diag_fator_r["enquadrado_anexo_iii"]:
            alerta += f" Estratégia Fator R: {diag_fator_r['orientacao']}"
        return alerta
