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
        despesas_folha_salarios: float,
        percentual_compras_simples: float = 0.0,
        percentual_compras_mei_sem_credito: float = 0.0,
        outras_despesas_operacionais: float = 0.0,
        total_despesas_balancete: float = 0.0
    ) -> Dict[str, Any]:
        """
        Analisa a vulnerabilidade da empresa em relação a custos que NÃO geram crédito pleno de IBS/CBS:
        - Folha de salários CLT e pró-labore (crédito vedado pela EC 132/2023).
        - Terceirizações/serviços de MEI ou PF (sem crédito).
        - Fornecedores/prestadores optantes pelo Simples Nacional (crédito restrito de ~3% a 5%).
        - Outros custos e despesas operacionais do balancete (sem crédito).
        """
        soma_insumos_folha = despesas_insumos_com_credito + despesas_folha_salarios
        if total_despesas_balancete > 0:
            if total_despesas_balancete >= soma_insumos_folha:
                outras_despesas_operacionais = round(total_despesas_balancete - soma_insumos_folha, 2)
            else:
                outras_despesas_operacionais = 0.0
            custo_total_operacional = round(total_despesas_balancete, 2)
        elif outras_despesas_operacionais > 0:
            custo_total_operacional = round(soma_insumos_folha + outras_despesas_operacionais, 2)
        else:
            custo_total_operacional = round(soma_insumos_folha, 2)

        if custo_total_operacional <= 0:
            return {
                "proporcao_insumos_pct": 0.0,
                "proporcao_credito_pleno_pct": 0.0,
                "intensidade_insumos_percentual": 0.0,
                "proporcao_folha_pct": 0.0,
                "proporcao_sem_credito_pct": 0.0,
                "proporcao_outras_despesas_pct": 0.0,
                "insumos_normal_valor": 0.0,
                "insumos_simples_valor": 0.0,
                "insumos_mei_valor": 0.0,
                "folha_valor": 0.0,
                "outras_despesas_valor": 0.0,
                "total_despesas_balancete": 0.0,
                "custo_total_operacional": 0.0,
                "classificacao_risco": "NEUTRO",
                "nivel_sensibilidade": "NEUTRO",
                "diagnostico": "Sem despesas informadas para análise de créditos operacionais.",
                "diagnostico_estrategico": "Sem despesas informadas para análise de créditos operacionais.",
                "cor_alerta": "slate"
            }

        # Ponderação do mix de compras/insumos
        pct_simples = min(100.0, max(0.0, float(percentual_compras_simples or 0.0)))
        pct_mei = min(100.0 - pct_simples, max(0.0, float(percentual_compras_mei_sem_credito or 0.0)))
        pct_normal = max(0.0, 100.0 - pct_simples - pct_mei)

        insumos_normal_valor = despesas_insumos_com_credito * (pct_normal / 100.0)
        insumos_simples_valor = despesas_insumos_com_credito * (pct_simples / 100.0)
        insumos_mei_valor = despesas_insumos_com_credito * (pct_mei / 100.0)

        # Custos que NÃO geram crédito pleno (Folha CLT + MEI/PF + Simples Nacional + Outras Despesas)
        custos_sem_credito_pleno = despesas_folha_salarios + insumos_mei_valor + insumos_simples_valor + outras_despesas_operacionais

        pct_sem_credito = round((custos_sem_credito_pleno / custo_total_operacional) * 100.0, 2)
        pct_credito_pleno = round((insumos_normal_valor / custo_total_operacional) * 100.0, 2)
        pct_folha = round((despesas_folha_salarios / custo_total_operacional) * 100.0, 2)
        pct_mei_custo = round((insumos_mei_valor / custo_total_operacional) * 100.0, 2)
        pct_simples_custo = round((insumos_simples_valor / custo_total_operacional) * 100.0, 2)
        pct_outras = round((outras_despesas_operacionais / custo_total_operacional) * 100.0, 2)

        if pct_sem_credito >= 60.0:
            risco = "ALTO_RISCO"
            diagnostico = (
                f"Forte pressão sobre a margem: {pct_sem_credito}% dos custos operacionais não geram crédito pleno de IBS/CBS "
                f"(folha CLT: {pct_folha}%, outras despesas/sem crédito: {pct_outras}%, serviços MEI: {pct_mei_custo}%, Simples com crédito restrito: {pct_simples_custo}%). "
                "Risco elevado de compressão de margem no novo modelo tributário."
            )
            cor = "rose"
        elif pct_sem_credito >= 40.0:
            risco = "MEDIO_RISCO"
            diagnostico = (
                f"Atenção moderada: {pct_sem_credito}% dos custos não possuem crédito pleno de IBS/CBS "
                f"(folha de pessoal e prestadores MEI/Simples Nacional e outras despesas operacionais). Apenas {pct_credito_pleno}% das despesas geram crédito amplo do Regime Normal."
            )
            cor = "amber"
        else:
            risco = "BAIXO_RISCO"
            diagnostico = (
                f"Bom perfil de crédito: {pct_credito_pleno}% dos custos operacionais são geradores de créditos plenos de IBS/CBS "
                "(aquisições de fornecedores do Regime Normal)."
            )
            cor = "emerald"

        return {
            "proporcao_insumos_pct": pct_credito_pleno,
            "proporcao_credito_pleno_pct": pct_credito_pleno,
            "intensidade_insumos_percentual": pct_credito_pleno,
            "proporcao_folha_pct": pct_folha,
            "proporcao_sem_credito_pct": pct_sem_credito,
            "proporcao_outras_despesas_pct": pct_outras,
            "insumos_normal_valor": round(insumos_normal_valor, 2),
            "insumos_simples_valor": round(insumos_simples_valor, 2),
            "insumos_mei_valor": round(insumos_mei_valor, 2),
            "folha_valor": round(despesas_folha_salarios, 2),
            "outras_despesas_valor": round(outras_despesas_operacionais, 2),
            "total_despesas_balancete": round(custo_total_operacional, 2),
            "custo_total_operacional": round(custo_total_operacional, 2),
            "classificacao_risco": risco,
            "nivel_sensibilidade": risco,
            "diagnostico": diagnostico,
            "diagnostico_estrategico": diagnostico,
            "cor_alerta": cor
        }

    @classmethod
    def auditar_mix_fornecedores_simples(
        cls,
        total_compras: float,
        percentual_compras_simples: float,
        percentual_compras_mei_sem_credito: float = 0.0,
        aliquota_padrao: float = 26.50,
        aliquota_media_credito_simples: float = 4.50
    ) -> Dict[str, Any]:
        """
        Calcula o crédito aproveitado considerando fornecedores do Regime Normal, Simples Nacional e MEI/Sem Crédito.
        """
        if total_compras <= 0:
            return {
                "total_compras": 0.0,
                "percentual_compras_simples": 0.0,
                "percentual_compras_mei": 0.0,
                "percentual_compras_normal": 0.0,
                "credito_potencial_total": 0.0,
                "credito_real_apurado": 0.0,
                "aliquota_media_credito_simples": aliquota_media_credito_simples,
                "aliquota_media_credito_ponderada": aliquota_padrao,
                "perda_anual_creditos": 0.0,
                "diagnostico": "Sem compras cadastradas para auditoria de fornecedores."
            }

        pct_simples = min(100.0, max(0.0, float(percentual_compras_simples or 0.0)))
        pct_mei = min(100.0 - pct_simples, max(0.0, float(percentual_compras_mei_sem_credito or 0.0)))
        pct_normal = max(0.0, 100.0 - pct_simples - pct_mei)

        compras_simples = total_compras * (pct_simples / 100.0)
        compras_mei = total_compras * (pct_mei / 100.0)
        compras_normal = total_compras * (pct_normal / 100.0)

        # Crédito gerado na hipótese ideal (tudo regime normal)
        credito_ideal = total_compras * (aliquota_padrao / 100.0)

        # Crédito real: normal gera alíquota cheia; simples gera crédito restrito ao DAS; MEI gera zero
        credito_normal = compras_normal * (aliquota_padrao / 100.0)
        credito_simples = compras_simples * (aliquota_media_credito_simples / 100.0)
        credito_mei = 0.0
        credito_real = credito_normal + credito_simples + credito_mei

        perda_anual = max(0.0, credito_ideal - credito_real)
        aliq_media_ponderada = round((credito_real / total_compras * 100.0), 2) if total_compras > 0 else aliquota_padrao

        diagnostico = (
            f"Mix de aquisições: {pct_normal:.1f}% Regime Normal (crédito pleno), "
            f"{pct_simples:.1f}% Simples Nacional (crédito restrito de {aliquota_media_credito_simples:.2f}%) e "
            f"{pct_mei:.1f}% MEI/sem crédito (0%). "
            f"Perda anual estimada em relação ao crédito pleno integral: R$ {perda_anual:,.2f}/ano."
        )

        return {
            "total_compras": round(total_compras, 2),
            "percentual_compras_simples": pct_simples,
            "percentual_compras_mei": pct_mei,
            "percentual_compras_normal": pct_normal,
            "aliquota_media_credito_simples": aliquota_media_credito_simples,
            "compras_simples": round(compras_simples, 2),
            "compras_mei": round(compras_mei, 2),
            "compras_normal": round(compras_normal, 2),
            "aliquota_media_credito_ponderada": aliq_media_ponderada,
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
        creditos_atuais_apurados: float,
        aliquota_media_credito_compras: float = 26.50,
        compras_reais_apuradas: float = 0.0,
        aliquota_padrao_reforma: float = 26.50
    ) -> Dict[str, Any]:
        """
        Calcula o volume de créditos e compras necessários para manter a margem líquida (break-even de créditos).
        Avalia o status em relação ao piso de equilíbrio: SUPERAVIT (confortável) vs DEFICIT (pressão de margem).
        """
        imposto_bruto_futuro = faturamento_anual * (aliquota_efetiva_futura / 100.0)
        imposto_liquido_futuro = max(0.0, imposto_bruto_futuro - creditos_atuais_apurados)
        delta_imposto = imposto_liquido_futuro - imposto_atual_anual

        # 1. Volume de créditos necessário para empatar com o imposto atual
        creditos_necessarios_break_even = max(0.0, imposto_bruto_futuro - imposto_atual_anual)

        # 2. Volume de compras no Regime Normal (alíquota cheia, meta estratégica de compras)
        aliq_regime_normal = aliquota_padrao_reforma if aliquota_padrao_reforma > 0 else 26.50
        compras_necessarias_break_even = (creditos_necessarios_break_even / (aliq_regime_normal / 100.0)) if aliq_regime_normal > 0 else 0.0
        pct_compras_sobre_receita = (compras_necessarias_break_even / faturamento_anual * 100.0) if faturamento_anual > 0 else 0.0

        aliq_cred = aliquota_media_credito_compras if aliquota_media_credito_compras > 0 else 26.50

        # 3. Compras reais apuradas e percentual sobre receita
        if compras_reais_apuradas > 0:
            compras_reais = compras_reais_apuradas
        elif creditos_atuais_apurados > 0 and aliq_cred > 0:
            compras_reais = creditos_atuais_apurados / (aliq_cred / 100.0)
        else:
            compras_reais = 0.0
        pct_compras_reais_sobre_receita = (compras_reais / faturamento_anual * 100.0) if faturamento_anual > 0 else 0.0

        # 4. Avaliação de cobertura e status de equilíbrio
        if creditos_necessarios_break_even > 0:
            razao_cobertura_pct = round((creditos_atuais_apurados / creditos_necessarios_break_even) * 100.0, 2)
        else:
            razao_cobertura_pct = 100.0 if creditos_atuais_apurados >= 0 else 0.0

        margem_seguranca_pct = round(razao_cobertura_pct - 100.0, 2)
        is_superavit = creditos_atuais_apurados >= creditos_necessarios_break_even
        status_equilibrio = "SUPERAVIT" if is_superavit else "DEFICIT"

        # 5. Reajuste de preços necessário para absorver o aumento de imposto
        if delta_imposto > 0 and faturamento_anual > 0:
            reajuste_preco_pct = round((delta_imposto / faturamento_anual) * 100.0, 2)
        else:
            reajuste_preco_pct = 0.0

        # 6. Diagnóstico didático e transparente
        if is_superavit:
            explicacao_didatica = (
                f"Piso de Equilíbrio: compras anuais mínimas de R$ {compras_necessarias_break_even:,.2f} ({pct_compras_sobre_receita:.2f}% da receita) "
                f"no Regime Normal para não haver aumento de carga tributária. Situação Real: compras de R$ {compras_reais:,.2f}/ano ({pct_compras_reais_sobre_receita:.2f}% da receita), "
                f"gerando cobertura de {razao_cobertura_pct:.1f}% (+{margem_seguranca_pct:.1f}% de margem de segurança). "
                f"Esse excedente de créditos sustenta a redução líquida de impostos apurada."
            )
        else:
            explicacao_didatica = (
                f"Piso de Equilíbrio: compras anuais de R$ {compras_necessarias_break_even:,.2f} ({pct_compras_sobre_receita:.2f}% da receita) "
                f"no Regime Normal ({aliq_regime_normal:.2f}% de crédito) para neutralizar a nova carga. Situação Real: as compras atuais cobrem {razao_cobertura_pct:.1f}% do crédito necessário. "
                f"Para preservar a margem líquida, recomenda-se priorizar compras no Regime Normal ou aplicar reajuste de preços de {reajuste_preco_pct:.2f}%."
            )

        return {
            "imposto_bruto_futuro": round(imposto_bruto_futuro, 2),
            "imposto_liquido_futuro": round(imposto_liquido_futuro, 2),
            "delta_imposto": round(delta_imposto, 2),
            "creditos_necessarios_break_even": round(creditos_necessarios_break_even, 2),
            "compras_necessarias_break_even": round(compras_necessarias_break_even, 2),
            "percentual_compras_sobre_receita": round(pct_compras_sobre_receita, 2),
            "compras_reais_apuradas": round(compras_reais, 2),
            "percentual_compras_reais_sobre_receita": round(pct_compras_reais_sobre_receita, 2),
            "creditos_reais_apurados": round(creditos_atuais_apurados, 2),
            "razao_cobertura_pct": razao_cobertura_pct,
            "margem_seguranca_pct": margem_seguranca_pct,
            "status_equilibrio": status_equilibrio,
            "aliquota_media_credito_compras": round(aliq_cred, 2),
            "aliquota_regime_normal_break_even": round(aliq_regime_normal, 2),
            "reajuste_preco_necessario_pct": reajuste_preco_pct,
            "explicacao_didatica": explicacao_didatica
        }
