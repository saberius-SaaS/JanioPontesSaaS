"""
Cálculo e Comparativo de Submodalidades do Lucro Real:
Lucro Real Trimestral (com trava legal dos 30% s/ prejuízos) vs
Lucro Real Anual por Estimativa (com balancetes de suspensão/redução e compensação integral no ano).
"""
from typing import List, Dict, Any
from .types import BalanceteTrimestralInput, SubmodalidadeRealResult


class LucroRealSubmodalidadesEngine:
    """Motor especializado em comparar apuração trimestral vs anual por estimativa."""

    @classmethod
    def analisar(
        cls,
        trimestres: List[BalanceteTrimestralInput],
        tipo_atividade: str = "SERVICOS_GERAIS",
        aliquota_iss: float = 0.05,
        aliquota_icms_efetiva: float = 0.04,
        aliquota_cpp_patronal: float = 0.288,
        prejuizo_acumulado_anterior: float = 0.0
    ) -> SubmodalidadeRealResult:
        """
        Executa a apuração lado a lado dos 4 trimestres.
        Analisa o impacto de oscilações, meses/trimestres de prejuízo e a trava dos 30%.
        """
        # Ordena por trimestre (1 a 4)
        trimestres_ordenados = sorted(trimestres, key=lambda t: t.trimestre)

        # 1. Apuração Trimestral (isolada e definitiva com trava de 30% em prejuízos acumulados)
        detalhes_trimestrais: List[Dict[str, Any]] = []
        total_irpj_trimestral = 0.0
        total_csll_trimestral = 0.0
        total_pis_cofins_trimestral = 0.0
        total_local_trimestral = 0.0
        total_cpp_trimestral = 0.0

        prejuizo_acumulado_trimestral = max(0.0, float(prejuizo_acumulado_anterior or 0.0))
        houve_prejuizo = False
        impacto_trava_30 = 0.0

        for t in trimestres_ordenados:
            rec = t.receita_bruta
            # Lucro Contábil do Trimestre
            if t.lucro_liquido_contabil is not None:
                lucro_tri = t.lucro_liquido_contabil
            else:
                custos_despesas = t.cmv_csp + t.despesas_pessoal + t.despesas_operacionais
                lucro_tri = rec - custos_despesas

            # PIS/COFINS (9.25% - créditos)
            base_creditos = t.cmv_csp + (t.despesas_operacionais * 0.50)
            debito_pis_cofins = rec * 0.0925
            credito_pis_cofins = min(base_creditos * 0.0925, debito_pis_cofins)
            pis_cofins_liq = round(max(0.0, debito_pis_cofins - credito_pis_cofins), 2)
            total_pis_cofins_trimestral += pis_cofins_liq

            # Tributo Local
            if tipo_atividade in ("COMERCIO", "INDUSTRIA"):
                tributo_local = round(rec * aliquota_icms_efetiva, 2)
            else:
                tributo_local = round(rec * aliquota_iss, 2)
            total_local_trimestral += tributo_local

            # CPP Folha
            cpp_tri = round(t.despesas_pessoal * aliquota_cpp_patronal, 2)
            total_cpp_trimestral += cpp_tri

            # IRPJ e CSLL Trimestrais com Trava dos 30%
            if lucro_tri < 0:
                houve_prejuizo = True
                prejuizo_acumulado_trimestral += abs(lucro_tri)
                irpj_tri = 0.0
                csll_tri = 0.0
                compensado = 0.0
            else:
                # Se há prejuízo acumulado de trimestres anteriores, compensa até 30% do lucro atual
                if prejuizo_acumulado_trimestral > 0:
                    teto_compensacao = lucro_tri * 0.30
                    compensado = min(prejuizo_acumulado_trimestral, teto_compensacao)
                    base_tributavel = lucro_tri - compensado
                    prejuizo_acumulado_trimestral -= compensado
                    # O prejuízo que ficou retido por causa da trava dos 30%:
                    prejuizo_remanescente_nao_usado = prejuizo_acumulado_trimestral
                    if prejuizo_remanescente_nao_usado > 0:
                        impacto_trava_30 += round(prejuizo_remanescente_nao_usado * 0.24, 2)  # 24% IRPJ+CSLL
                else:
                    compensado = 0.0
                    base_tributavel = lucro_tri

                # IRPJ: 15% + 10% adicional s/ excedente de R$ 60.000/trimestre
                irpj_basico = base_tributavel * 0.15
                adicional_irpj = max(0.0, (base_tributavel - 60_000.0) * 0.10)
                irpj_tri = round(irpj_basico + adicional_irpj, 2)

                # CSLL: 9%
                csll_tri = round(base_tributavel * 0.09, 2)

            total_irpj_trimestral += irpj_tri
            total_csll_trimestral += csll_tri

            detalhes_trimestrais.append({
                "trimestre": t.trimestre,
                "receita": rec,
                "lucro_apurado": round(lucro_tri, 2),
                "compensacao_prejuizo": round(compensado, 2),
                "irpj": irpj_tri,
                "csll": csll_tri,
                "pis_cofins": pis_cofins_liq,
                "tributo_local": tributo_local,
                "cpp": cpp_tri,
                "total_trimestre": round(irpj_tri + csll_tri + pis_cofins_liq + tributo_local + cpp_tri, 2)
            })

        total_trimestral = round(
            total_irpj_trimestral + total_csll_trimestral + total_pis_cofins_trimestral + total_local_trimestral + total_cpp_trimestral,
            2
        )

        # 2. Apuração Anual por Estimativa (Compensação Integral no Exercício Fiscal com Trava 30% para Anteriores)
        lucro_anual_consolidado = sum(d["lucro_apurado"] for d in detalhes_trimestrais)
        lucro_anual_bruto = max(0.0, lucro_anual_consolidado)
        prej_anual_disp = max(0.0, float(prejuizo_acumulado_anterior or 0.0))
        limite_anual_30 = round(lucro_anual_bruto * 0.30, 2)
        compensado_anual = min(prej_anual_disp, limite_anual_30) if lucro_anual_bruto > 0 else 0.0
        base_anual_real = max(0.0, round(lucro_anual_bruto - compensado_anual, 2))

        irpj_anual_basico = base_anual_real * 0.15
        adicional_anual = max(0.0, (base_anual_real - 240_000.0) * 0.10)
        total_irpj_anual = round(irpj_anual_basico + adicional_anual, 2)
        total_csll_anual = round(base_anual_real * 0.09, 2)

        total_anual_estimativa = round(
            total_irpj_anual + total_csll_anual + total_pis_cofins_trimestral + total_local_trimestral + total_cpp_trimestral,
            2
        )

        diferenca_economia = round(abs(total_trimestral - total_anual_estimativa), 2)

        # 3. Regra de Recomendação e Justificativa Técnica
        if houve_prejuizo and total_anual_estimativa < total_trimestral:
            recomendada = "LUCRO REAL ANUAL POR ESTIMATIVA (Com Balanços de Suspensão/Redução)"
            justificativa = (
                f"A empresa apresentou oscilação de resultados com trimestre deficitário. "
                f"A apuração Anual por Estimativa evita a trava dos 30% na compensação de prejuízos, "
                f"gerando uma economia direta de R$ {diferenca_economia:,.2f} no ano em relação ao Trimestral."
            )
        else:
            recomendada = "LUCRO REAL TRIMESTRAL"
            justificativa = (
                "A empresa apresentou lucros constantes e positivos em todos os trimestres analisados. "
                "O Lucro Real Trimestral é mais vantajoso pela previsibilidade, encerramento definitivo das "
                "obrigações a cada 3 meses e possibilidade de parcelamento do imposto em até 3 quotas (com juros SELIC)."
            )

        return SubmodalidadeRealResult(
            modalidade_recomendada=recomendada,
            total_trimestral=total_trimestral,
            total_anual_estimativa=total_anual_estimativa,
            diferenca_economia=diferenca_economia,
            houve_prejuizo_trimestral=houve_prejuizo,
            impacto_trava_30_pct=round(impacto_trava_30, 2),
            trimestres_detalhes=detalhes_trimestrais,
            justificativa_tecnica=justificativa
        )
