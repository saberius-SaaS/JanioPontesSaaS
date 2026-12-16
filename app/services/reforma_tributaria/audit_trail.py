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
        amparo_legal_setor: str,
        auditoria_fornecedores: Dict[str, Any] = None,
        aliquota_cbs: float = 8.80,
        aliquota_ibs: float = 17.70
    ) -> List[Dict[str, Any]]:
        """
        Monta a trilha completa de passos do cálculo.
        """
        delta = imposto_liquido - tributo_atual
        variacao_pct = (delta / tributo_atual * 100.0) if tributo_atual > 0 else 0.0

        # Passo 5: Detalhamento da fórmula aberta de créditos
        c_norm = auditoria_fornecedores.get("compras_normal", 0.0) if auditoria_fornecedores else 0.0
        c_simp = auditoria_fornecedores.get("compras_simples", 0.0) if auditoria_fornecedores else 0.0
        aliq_s = auditoria_fornecedores.get("aliquota_media_credito_simples", 4.50) if auditoria_fornecedores else 4.50

        if c_simp > 0:
            cred_n = c_norm * (aliquota_padrao / 100.0)
            cred_s = c_simp * (aliq_s / 100.0)
            partes_formula = []
            if c_norm > 0:
                partes_formula.append(f"{_format_brl(cred_n)} ({aliquota_padrao:.2f}% s/ {_format_brl(c_norm)} - Aquisições do Regime Normal)")
            partes_formula.append(f"{_format_brl(cred_s)} ({aliq_s:.2f}% s/ {_format_brl(c_simp)} - Aquisições do Simples Nacional)")
            formula_5 = " + ".join(partes_formula)
            if len(partes_formula) > 1:
                formula_5 += f" = {_format_brl(creditos_apropriados)}"
            memoria_5 = (
                f"Apropriação de créditos sobre aquisições: alíquota integral ({aliquota_padrao:.2f}%) para fornecedores do Regime Normal "
                f"e crédito restrito ({aliq_s:.2f}%) para fornecedores optantes pelo Simples Nacional "
                f"(art. 156-A, § 1º, VIII da CF/88; vedado crédito sobre folha de pagamento)."
            )
        elif creditos_apropriados > 0:
            base_normal = c_norm if c_norm > 0 else (creditos_apropriados / (aliquota_padrao / 100.0) if aliquota_padrao > 0 else 0.0)
            if base_normal > 0:
                formula_5 = f"{_format_brl(creditos_apropriados)} ({aliquota_padrao:.2f}% s/ {_format_brl(base_normal)} - Aquisições do Regime Normal)"
            else:
                formula_5 = f"{_format_brl(creditos_apropriados)} ({aliquota_padrao:.2f}% s/ aquisições do Regime Normal)"
            memoria_5 = (
                f"Apropriação integral de créditos sobre aquisições à alíquota de referência ({aliquota_padrao:.2f}%), "
                "conforme art. 156-A, § 1º, VIII da CF/88 (vedado crédito sobre folha de pessoal)."
            )
        else:
            formula_5 = f"Créditos Admitidos = {_format_brl(0.0)}"
            memoria_5 = "Sem créditos admitidos sobre compras/insumos declarados."

        # Passo 7: Texto contextualizado ao regime tributário
        is_simples = "SIMPLES" in regime_atual.upper()
        if is_simples:
            memoria_7 = (
                "Variação líquida sobre tributos do consumo substituídos (PIS, COFINS, ISS/ICMS). "
                "No Simples Nacional, aplica-se caso opte pelo Simples Misto; se mantiver o Simples Tradicional, "
                "o recolhimento continua no DAS sem variação compulsória."
            )
        else:
            memoria_7 = (
                f"Variação líquida sobre os tributos do consumo substituídos pela Reforma (PIS, COFINS e ICMS/ISS no {regime_atual}). "
                "IRPJ e CSLL continuam regidos pelas normas vigentes da tributação sobre o lucro."
            )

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
                "formula": f"{aliquota_padrao:.2f}% (CBS {aliquota_cbs:.2f}% + IBS {aliquota_ibs:.2f}% de referência nacional)".replace(".", ","),
                "valor": aliquota_padrao,
                "subtotal": f"{aliquota_padrao:.2f}%".replace(".", ","),
                "fundamento_legal": "Resolução SF nº 61/2026, Comitê Gestor do IBS e LC 214/2025",
                "amparo_legal": "Resolução SF nº 61/2026, Comitê Gestor do IBS e LC 214/2025",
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
                "formula": formula_5,
                "valor": round(creditos_apropriados, 2),
                "subtotal": _format_brl(creditos_apropriados),
                "fundamento_legal": "Art. 156-A, § 1º, VIII da CF/88 (Não-cumulatividade plena sobre base financeira)",
                "amparo_legal": "Art. 156-A, § 1º, VIII da CF/88 (Não-cumulatividade plena sobre base financeira)",
                "memoria_calculo": memoria_5,
                "observacao": memoria_5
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
                "memoria_calculo": memoria_7,
                "observacao": memoria_7
            }
        ]

        return linhas
