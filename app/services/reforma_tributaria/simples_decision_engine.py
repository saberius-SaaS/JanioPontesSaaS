"""
Motor de Decisão para Optantes do Simples Nacional (EC 132/2023 - Art. 146 da CF/88).
Compara o Simples Tradicional (tudo na guia DAS) versus o Simples Misto/Híbrido (IBS e CBS por fora),
ponderando o perfil dos adquirentes (B2B vs B2C) e a alavancagem de créditos sobre compras.
"""
from typing import Dict, Any


class SimplesDecisionEngine:
    """Motor de arbitragem e recomendação para o Simples Nacional."""

    @classmethod
    def avaliar_cenarios_simples(
        cls,
        faturamento_anual: float,
        aliquota_das_atual: float,
        percentual_b2b: float,
        compras_anuais_com_credito: float,
        aliquota_padrao_reforma: float = 26.50,
        fator_das_sem_consumo: float = 0.50  # fatia do DAS que corresponde a IRPJ, CSLL e CPP
    ) -> Dict[str, Any]:
        """
        Executa a simulação comparativa entre Simples Tradicional e Simples Misto.
        """
        if faturamento_anual <= 0:
            return {
                "recomendacao": "SEM_DADOS",
                "motivo": "Faturamento anual não informado.",
                "detalhes": {}
            }

        if aliquota_das_atual <= 0:
            aliquota_das_atual = 8.50

        # 1. CENÁRIO A: SIMPLES TRADICIONAL
        # Recolhimento total no DAS
        custo_das_tradicional = faturamento_anual * (aliquota_das_atual / 100.0)
        
        # Desconto comercial estimado que clientes B2B tendem a exigir para compensar a perda do crédito integral
        # Crédito perdido pelo comprador B2B: ~20% sobre o faturamento vendido a ele
        vendas_b2b = faturamento_anual * (percentual_b2b / 100.0)
        perda_comercial_b2b = vendas_b2b * 0.15 if percentual_b2b > 30.0 else 0.0
        custo_efetivo_tradicional = custo_das_tradicional + perda_comercial_b2b

        # 2. CENÁRIO B: SIMPLES MISTO / HÍBRIDO
        # DAS reduzido (apenas renda e previdência: IRPJ, CSLL, CPP)
        aliquota_das_reduzida = aliquota_das_atual * fator_das_sem_consumo
        custo_das_misto = faturamento_anual * (aliquota_das_reduzida / 100.0)

        # IBS e CBS recolhidos por fora no regime não-cumulativo pleno
        ibs_cbs_bruto = faturamento_anual * (aliquota_padrao_reforma / 100.0)
        creditos_compras = compras_anuais_com_credito * (aliquota_padrao_reforma / 100.0)
        ibs_cbs_liquido = max(0.0, ibs_cbs_bruto - creditos_compras)

        # Custo total no Simples Misto
        custo_total_misto = custo_das_misto + ibs_cbs_liquido

        # 3. VEREDITO E ARBITRAGEM
        diferenca_anual = custo_efetivo_tradicional - custo_total_misto
        economia_direta_tributos = abs(custo_total_misto - custo_das_tradicional)
        vantagem_liquida_comercial = abs(diferenca_anual)

        aliq_credito_texto = f"{aliquota_padrao_reforma:.2f}%".replace(".00%", "%")

        if percentual_b2b <= 35.0:
            recomendacao = "SIMPLES_TRADICIONAL"
            opcao_recomendada = "TRADICIONAL"
            economia_anual = economia_direta_tributos
            resumo = (
                f"Permanecer no Simples Tradicional. Como {100.0 - percentual_b2b:.0f}% das vendas são para pessoas físicas (B2C) "
                f"ou pequenas empresas, o recolhimento unificado no DAS gera uma economia tributária direta em caixa de "
                f"R$ {economia_direta_tributos:,.2f}/ano sem impacto relevante na competitividade comercial."
            )
        elif diferenca_anual > 0:
            recomendacao = "SIMPLES_MISTO"
            opcao_recomendada = "MISTO"
            economia_anual = diferenca_anual
            resumo = (
                f"Optar pelo Simples Misto (IBS/CBS por fora). Com {percentual_b2b:.0f}% de vendas para clientes PJ (B2B), "
                f"destacar a alíquota de {aliq_credito_texto} transfere crédito integral da operação aos compradores. "
                f"Essa proteção comercial compensa a apuração por fora e equilibra o risco de concessão de descontos frente ao Simples Tradicional."
            )
        else:
            recomendacao = "SIMPLES_TRADICIONAL"
            opcao_recomendada = "TRADICIONAL"
            economia_anual = economia_direta_tributos
            resumo = (
                f"Manter o Simples Tradicional. O recolhimento unificado no DAS preserva uma economia tributária direta de caixa de "
                f"R$ {economia_direta_tributos:,.2f}/ano frente ao Simples Misto (R$ {custo_total_misto:,.2f}/ano). "
                f"Mesmo considerando a pressão comercial por créditos de clientes B2B (estimada em até R$ {perda_comercial_b2b:,.2f}/ano), "
                f"o Simples Tradicional preserva a melhor eficiência de caixa líquido para a empresa."
            )

        return {
            "recomendacao": recomendacao,
            "opcao_recomendada": opcao_recomendada,
            "percentual_b2b": percentual_b2b,
            "aliquota_credito_transferido_misto": aliquota_padrao_reforma,
            "resumo_executivo": resumo,
            "explicacao": resumo,
            "economia_anual_estimada": round(economia_anual, 2),
            "economia_tributaria_direta": round(economia_direta_tributos, 2),
            "risco_comercial_b2b": round(perda_comercial_b2b, 2),
            "vantagem_liquida_comercial": round(vantagem_liquida_comercial, 2),
            "vantagem_anual_misto": round(diferenca_anual, 2),
            "cenario_tradicional": {
                "custo_tributario_total": round(custo_das_tradicional, 2),
                "custo_tributario_direto": round(custo_das_tradicional, 2),
                "custo_das_anual": round(custo_das_tradicional, 2),
                "aliquota_das_efetiva": aliquota_das_atual,
                "aliquota_credito_transferido": round(aliquota_das_atual * 0.40, 2),
                "risco_comercial_b2b": round(perda_comercial_b2b, 2),
                "custo_efetivo_ponderado": round(custo_efetivo_tradicional, 2)
            },
            "cenario_misto": {
                "custo_tributario_total": round(custo_total_misto, 2),
                "custo_tributario_direto": round(custo_total_misto, 2),
                "custo_total_misto": round(custo_total_misto, 2),
                "custo_das_reduzido": round(custo_das_misto, 2),
                "aliquota_das_reduzida": round(aliquota_das_reduzida, 2),
                "aliquota_credito_transferido": aliquota_padrao_reforma,
                "ibs_cbs_bruto": round(ibs_cbs_bruto, 2),
                "creditos_compras": round(creditos_compras, 2),
                "ibs_cbs_liquido": round(ibs_cbs_liquido, 2),
                "risco_comercial_b2b": 0.0,
                "custo_efetivo_ponderado": round(custo_total_misto, 2)
            }
        }
