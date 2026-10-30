"""
Gerador de Memória de Cálculo Auditável da Reforma Tributária (Audit Trail).
Assegura a incontestabilidade matemática e jurídica expondo a fórmula aberta,
valores intermediários e fundamentação legal de cada linha do diagnóstico.
"""
from typing import Dict, Any, List


def _format_brl(val: float) -> str:
    """Formata valor float no padrão monetário brasileiro R$ 1.234,56."""
    negativo = val < 0
    val_abs = abs(val)
    partes = f"{val_abs:,.2f}".split(".")
    inteiro = partes[0].replace(",", ".")
    decimal = partes[1]
    sinal = "- " if negativo else ""
    return f"{sinal}R$ {inteiro},{decimal}"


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
                "titulo": "Base de Cálculo Bruta do Exercício",
                "item": "Base de Cálculo Bruta do Exercício",
                "formula": f"Faturamento Bruto = {_format_brl(faturamento_bruto)}",
                "valor": round(faturamento_bruto, 2),
                "subtotal": _format_brl(faturamento_bruto),
                "fundamento_legal": "Art. 156-A, § 1º, V da CF/88 (Valor da Operação no Destino)",
                "amparo_legal": "Art. 156-A, § 1º, V da CF/88 (Valor da Operação no Destino)",
                "memoria_calculo": "Faturamento anual bruto declarado extraído dos relatórios contábeis e fiscais da empresa.",
                "observacao": "Faturamento anual bruto declarado extraído dos relatórios contábeis e fiscais da empresa."
            },
            {
                "passo": 2,
                "titulo": "Alíquota de Referência Padrão (CBS + IBS)",
                "item": "Alíquota de Referência Padrão (CBS + IBS)",
                "formula": f"{aliquota_padrao:.2f}% (CBS 8,80% + IBS 17,70% de referência nacional)".replace(".", ","),
                "valor": aliquota_padrao,
                "subtotal": f"{aliquota_padrao:.2f}%".replace(".", ","),
                "fundamento_legal": "Resoluções do Comitê Gestor do IBS e Ministério da Fazenda / PLP 68/2024",
                "amparo_legal": "Resoluções do Comitê Gestor do IBS e Ministério da Fazenda / PLP 68/2024",
                "memoria_calculo": "Alíquota padrão consolidada de referência nacional estimada para equilíbrio fiscal.",
                "observacao": "Alíquota padrão consolidada de referência nacional estimada para equilíbrio fiscal."
            },
            {
                "passo": 3,
                "titulo": "Benefício Constitucional Setorial",
                "item": "Benefício Constitucional Setorial",
                "formula": f"{aliquota_padrao:.2f}% x (100% - {reducao_setorial_pct:.0f}%) = {aliquota_efetiva:.2f}%".replace(".", ","),
                "valor": aliquota_efetiva,
                "subtotal": f"{aliquota_efetiva:.2f}% (Redução de {reducao_setorial_pct:.0f}%)".replace(".", ","),
                "fundamento_legal": amparo_legal_setor,
                "amparo_legal": amparo_legal_setor,
                "memoria_calculo": f"Aplicação do redutor legal de {reducao_setorial_pct:.0f}% em razão do enquadramento setorial ({setor_chave}).",
                "observacao": f"Aplicação do redutor legal de {reducao_setorial_pct:.0f}% em razão do enquadramento setorial ({setor_chave})."
            },
            {
                "passo": 4,
                "titulo": "Imposto Bruto Apurado (Antes dos Créditos)",
                "item": "Imposto Bruto Apurado (Antes dos Créditos)",
                "formula": f"{_format_brl(faturamento_bruto)} x {aliquota_efetiva:.2f}%".replace(".", ","),
                "valor": round(imposto_bruto, 2),
                "subtotal": _format_brl(imposto_bruto),
                "fundamento_legal": "Art. 156-A e Art. 195, V da CF/88",
                "amparo_legal": "Art. 156-A e Art. 195, V da CF/88",
                "memoria_calculo": "Incidência da alíquota efetiva sobre a receita antes de qualquer dedução de créditos.",
                "observacao": "Incidência da alíquota efetiva sobre a receita antes de qualquer dedução de créditos."
            },
            {
                "passo": 5,
                "titulo": "Créditos Legais sobre Insumos e Aquisições",
                "item": "Créditos Legais sobre Insumos e Aquisições",
                "formula": f"Créditos Admitidos = {_format_brl(creditos_apropriados)}",
                "valor": round(creditos_apropriados, 2),
                "subtotal": _format_brl(creditos_apropriados),
                "fundamento_legal": "Art. 156-A, § 1º, VIII da CF/88 (Não-cumulatividade plena sobre base financeira)",
                "amparo_legal": "Art. 156-A, § 1º, VIII da CF/88 (Não-cumulatividade plena sobre base financeira)",
                "memoria_calculo": "Apropriação integral de créditos sobre aquisições à alíquota padrão dos fornecedores (26,50%), conforme art. 156-A, § 1º, VIII da CF/88, combinada com redutor setorial na saída (vedado crédito sobre folha de pessoal).",
                "observacao": "Apropriação integral de créditos sobre aquisições à alíquota padrão dos fornecedores (26,50%), conforme art. 156-A, § 1º, VIII da CF/88, combinada com redutor setorial na saída (vedado crédito sobre folha de pessoal)."
            },
            {
                "passo": 6,
                "titulo": "Tributo Líquido a Recolher na Reforma",
                "item": "Tributo Líquido a Recolher na Reforma",
                "formula": f"{_format_brl(imposto_bruto)} - {_format_brl(creditos_apropriados)} = {_format_brl(imposto_liquido)}",
                "valor": round(imposto_liquido, 2),
                "subtotal": _format_brl(imposto_liquido),
                "fundamento_legal": "Art. 156-A da CF/88 e Regras de Apuração Periódica do IBS/CBS",
                "amparo_legal": "Art. 156-A da CF/88 e Regras de Apuração Periódica do IBS/CBS",
                "memoria_calculo": "Desembolso líquido anual definitivo no novo modelo tributário não-cumulativo.",
                "observacao": "Desembolso líquido anual definitivo no novo modelo tributário não-cumulativo."
            },
            {
                "passo": 7,
                "titulo": "Comparativo com a Carga Tributária Atual",
                "item": "Comparativo com a Carga Tributária Atual",
                "formula": f"{_format_brl(imposto_liquido)} (IBS/CBS) - {_format_brl(tributo_atual)} (Consumo - {regime_atual}) = {_format_brl(delta)}",
                "valor": round(delta, 2),
                "subtotal": f"{_format_brl(delta)} ({variacao_pct:+.2f}%)".replace(".", ","),
                "fundamento_legal": "Demonstrativo Comparativo de Transição Econômico-Fiscal (EC 132/23)",
                "amparo_legal": "Demonstrativo Comparativo de Transição Econômico-Fiscal (EC 132/23)",
                "memoria_calculo": "Variação líquida sobre tributos do consumo substituídos (PIS, COFINS, ISS/ICMS). No Simples Nacional, aplica-se caso opte pelo Simples Misto; se mantiver o Simples Tradicional, o recolhimento continua no DAS sem variação compulsória.",
                "observacao": "Variação líquida sobre tributos do consumo substituídos (PIS, COFINS, ISS/ICMS). No Simples Nacional, aplica-se caso opte pelo Simples Misto; se mantiver o Simples Tradicional, o recolhimento continua no DAS sem variação compulsória."
            }
        ]

        return linhas
