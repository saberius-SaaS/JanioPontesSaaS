"""
Analisador de Créditos e Ponto de Equilíbrio (Break-Even) da Reforma Tributária.
Diagnóstico especializado para empresas do Lucro Real e Lucro Presumido:
- Termômetro Insumo vs. Folha de Pagamento (perda de créditos de pessoal).
- Auditor de Fornecedores Simples Nacional vs. Regime Normal.
- Ponto de Equilíbrio (Volume de créditos e repasse de preços necessários).
"""
from typing import Dict, Any


class CreditAnalyzer:
    """Ferramentas analíticas de geração e aproveitamento de créditos."""

    @classmethod
    def analisar_termometro_folha_vs_insumos(
        cls,
        despesas_insumos_com_credito: float,
        despesas_folha_salarios: float
    ) -> Dict[str, Any]:
        """
        Analisa a vulnerabilidade da empresa em relação à vedação de créditos sobre folha de salários.
        """
        custo_total_operacional = despesas_insumos_com_credito + despesas_folha_salarios

        if custo_total_operacional <= 0:
            return {
                "proporcao_insumos_pct": 0.0,
                "proporcao_folha_pct": 0.0,
                "classificacao_risco": "NEUTRO",
                "diagnostico": "Sem despesas informadas para análise de folha.",
                "cor_alerta": "slate"
            }

        pct_insumos = round((despesas_insumos_com_credito / custo_total_operacional) * 100.0, 2)
        pct_folha = round((despesas_folha_salarios / custo_total_operacional) * 100.0, 2)

        if pct_folha >= 65.0:
            risco = "ALTO_RISCO"
            diagnostico = (
                f"Forte pressão sobre a margem: {pct_folha}% dos custos operacionais concentram-se em folha de pagamento, "
                "a qual NÃO gerará créditos de IBS/CBS na Reforma Tributária."
            )
            cor = "rose"
        elif pct_folha >= 40.0:
            risco = "MEDIO_RISCO"
            diagnostico = (
                f"Atenção moderada: {pct_folha}% dos custos estão em pessoal. "
                "Será essencial maximizar os créditos sobre aluguéis PJ, energia e insumos operacionais."
            )
            cor = "amber"
        else:
            risco = "BAIXO_RISCO"
            diagnostico = (
                f"Excelente perfil de crédito: {pct_insumos}% dos custos são geradores de créditos plenos de IBS/CBS."
            )
            cor = "emerald"

        return {
            "proporcao_insumos_pct": pct_insumos,
            "proporcao_folha_pct": pct_folha,
            "classificacao_risco": risco,
            "diagnostico": diagnostico,
            "cor_alerta": cor
        }

    @classmethod
    def auditar_mix_fornecedores_simples(
        cls,
        total_compras: float,
        percentual_compras_simples: float,
        aliquota_padrao: float = 26.50,
        aliquota_media_credito_simples: float = 5.00
    ) -> Dict[str, Any]:
        """
        Calcula o crédito aproveitado vs o crédito que seria aproveitado se 100% das compras fossem do Regime Normal.
        """
        if total_compras <= 0:
            return {
                "credito_potencial_total": 0.0,
                "credito_real_apurado": 0.0,
                "perda_anual_creditos": 0.0,
                "diagnostico": "Sem compras cadastradas para auditoria de fornecedores."
            }

        compras_simples = total_compras * (percentual_compras_simples / 100.0)
        compras_normal = total_compras - compras_simples

        # Crédito gerado na hipótese ideal (tudo regime normal)
        credito_ideal = total_compras * (aliquota_padrao / 100.0)

        # Crédito real: normal gera alíquota cheia; simples gera crédito restrito ao DAS (ex: 5%)
        credito_normal = compras_normal * (aliquota_padrao / 100.0)
        credito_simples = compras_simples * (aliquota_media_credito_simples / 100.0)
        credito_real = credito_normal + credito_simples

        perda_anual = max(0.0, credito_ideal - credito_real)

        diagnostico = (
            f"Ao adquirir {percentual_compras_simples}% de fornecedores optantes pelo Simples Nacional sem regime híbrido, "
            f"a empresa deixa de tomar R$ {perda_anual:,.2f}/ano em créditos plenos de IBS/CBS."
        )

        return {
            "total_compras": round(total_compras, 2),
            "percentual_compras_simples": percentual_compras_simples,
            "credito_potencial_total": round(credito_ideal, 2),
            "credito_real_apurado": round(credito_real, 2),
            "perda_anual_creditos": round(perda_anual, 2),
            "diagnostico": diagnostico
        }

    @classmethod
    def calcular_ponto_equilibrio(
        cls,
        faturamento_anual: float,
        imposto_atual_anual: float,
        aliquota_efetiva_futura: float,
        creditos_atuais_apurados: float
    ) -> Dict[str, Any]:
        """
        Calcula o volume de créditos e o reajuste nos preços de venda necessários para manter a margem líquida.
        """
        imposto_bruto_futuro = faturamento_anual * (aliquota_efetiva_futura / 100.0)
        imposto_liquido_futuro = max(0.0, imposto_bruto_futuro - creditos_atuais_apurados)
        delta_imposto = imposto_liquido_futuro - imposto_atual_anual

        # 1. Volume de créditos necessário para empatar com o imposto atual
        # Imposto Bruto Futuro - Créditos Necessários = Imposto Atual
        creditos_necessarios_break_even = max(0.0, imposto_bruto_futuro - imposto_atual_anual)

        # 2. Reajuste de preços necessário para absorver o aumento de imposto
        if delta_imposto > 0 and faturamento_anual > 0:
            reajuste_preco_pct = round((delta_imposto / faturamento_anual) * 100.0, 2)
        else:
            reajuste_preco_pct = 0.0

        return {
            "imposto_bruto_futuro": round(imposto_bruto_futuro, 2),
            "imposto_liquido_futuro": round(imposto_liquido_futuro, 2),
            "delta_imposto": round(delta_imposto, 2),
            "creditos_necessarios_break_even": round(creditos_necessarios_break_even, 2),
            "reajuste_preco_necessario_pct": reajuste_preco_pct
        }
