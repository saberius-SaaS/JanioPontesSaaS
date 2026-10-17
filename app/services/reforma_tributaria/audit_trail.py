"""
Gerador de Memória de Cálculo Auditável da Reforma Tributária (Audit Trail).
Assegura a incontestabilidade matemática e jurídica expondo a fórmula aberta,
valores intermediários e fundamentação legal de cada linha do diagnóstico.
"""
from typing import Dict, Any, List


class AuditTrail:
    """Montador do memorial de cálculo descritivo e auditável."""

    @classmethod
    def gerar_memoria_calculo(
        cls,
        faturamento_bruto: float,
        regime_atual: str,
        setor_chave: str,
        aliquota_padrao: float,
        reducao_setorial_pct: float,
        aliquota_efetiva: float,
        imposto_bruto: float,
        creditos_apropriados: float,
        imposto_liquido: float,
        tributo_atual: float,
        amparo_legal_setor: str
    ) -> List[Dict[str, Any]]:
        """
        Monta a trilha completa de passos do cálculo.
        """
        delta = imposto_liquido - tributo_atual
        variacao_pct = (delta / tributo_atual * 100.0) if tributo_atual > 0 else 0.0

        linhas = [
            {
                "passo": 1,
                "item": "Base de Cálculo Bruta do Exercício",
                "formula": f"R$ {faturamento_bruto:,.2f}",
                "valor": round(faturamento_bruto, 2),
                "amparo_legal": "Art. 156-A, § 1º, V da CF/88 (Valor da Operação no Destino)",
                "observacao": "Faturamento anual bruto declarado extraído dos relatórios contábeis/fiscais."
            },
            {
                "passo": 2,
                "item": "Alíquota de Referência Padrão (CBS + IBS)",
                "formula": f"{aliquota_padrao:.2f}% (CBS + IBS estimados)",
                "valor": aliquota_padrao,
                "amparo_legal": "Resoluções do Comitê Gestor do IBS e do Ministério da Fazenda / PLP 68/2024",
                "observacao": "Alíquota padrão consolidada de referência nacional."
            },
            {
                "passo": 3,
                "item": "Benefício Constitucional Setorial",
                "formula": f"{aliquota_padrao:.2f}% x (100% - {reducao_setorial_pct:.0f}%) = {aliquota_efetiva:.2f}%",
                "valor": aliquota_efetiva,
                "amparo_legal": amparo_legal_setor,
                "observacao": f"Aplicação do redutor legal de {reducao_setorial_pct:.0f}% em razão do enquadramento setorial ({setor_chave})."
            },
            {
                "passo": 4,
                "item": "Imposto Bruto Apurado (Antes dos Créditos)",
                "formula": f"R$ {faturamento_bruto:,.2f} x {aliquota_efetiva:.2f}%",
                "valor": round(imposto_bruto, 2),
                "amparo_legal": "Art. 156-A e Art. 195, V da CF/88",
                "observacao": "Incidência da alíquota sobre a receita antes de qualquer dedução."
            },
            {
                "passo": 5,
                "item": "Créditos Legais sobre Insumos e Aquisições",
                "formula": f"Créditos Admitidos = R$ {creditos_apropriados:,.2f}",
                "valor": round(creditos_apropriados, 2),
                "amparo_legal": "Art. 156-A, § 1º, VIII da CF/88 (Não-cumulatividade plena sobre base financeira)",
                "observacao": "Apropriação de créditos sobre insumos, compras de mercadorias, aluguéis PJ e energia elétrica (vedado crédito sobre folha de pagamento)."
            },
            {
                "passo": 6,
                "item": "Tributo Líquido a Recolher na Reforma",
                "formula": f"R$ {imposto_bruto:,.2f} - R$ {creditos_apropriados:,.2f} = R$ {imposto_liquido:,.2f}",
                "valor": round(imposto_liquido, 2),
                "amparo_legal": "Art. 156-A da CF/88 e Regras de Apuração Periódica do IBS/CBS",
                "observacao": "Desembolso líquido anual definitivo no novo modelo tributário."
            },
            {
                "passo": 7,
                "item": "Comparativo com a Carga Tributária Atual",
                "formula": f"R$ {imposto_liquido:,.2f} (Reforma) - R$ {tributo_atual:,.2f} ({regime_atual}) = R$ {delta:,.2f} ({variacao_pct:+.2f}%)",
                "valor": round(delta, 2),
                "amparo_legal": "Demonstrativo Comparativo de Transição Econômico-Fiscal",
                "observacao": "Variação líquida anual nominal (R$) e percentual sobre o imposto anteriormente suportado."
            }
        ]

        return linhas
