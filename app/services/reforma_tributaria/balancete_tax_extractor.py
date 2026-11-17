"""
Extrator especializado de tributos sobre o faturamento a partir de Balancetes Analíticos (Domínio Sistemas).

Apura com rigor contábil:
- Simples Nacional / Guia DAS
- ICMS sobre Vendas / Faturamento
- ISS / ISSQN sobre Serviços
- Alíquota Efetiva Total de Consumo (ICMS + ISSQN)
"""
import re
from typing import Dict, List, Optional


def parse_float_br(valor_str: Optional[str]) -> float:
    """Converte strings no padrão brasileiro (ex: 1.250.340,50 ou R$ 10.000,00) em float."""
    if not valor_str:
        return 0.0
    if isinstance(valor_str, (int, float)):
        return float(valor_str)
    
    s = str(valor_str).replace("R$", "").replace("\xa0", "").strip()
    is_negativo = False
    if s.startswith("(") and s.endswith(")"):
        is_negativo = True
        s = s[1:-1].strip()
    elif s.startswith("-"):
        is_negativo = True
        s = s[1:].strip()

    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    
    s = re.sub(r"[^\d.]", "", s)
    if not s:
        return 0.0
    try:
        val = float(s)
        return -val if is_negativo else val
    except ValueError:
        return 0.0


class BalanceteTaxExtractor:
    """Extrai e calcula alíquotas efetivas de tributos sobre o faturamento a partir do balancete."""

    PALAVRAS_CHAVE_SN = [
        "SIMPLES NACIONAL", "SUPER SIMPLES", "GUIA DAS", "DAS - ", "DAS UNIFICADO",
        "IMPOSTO DO SIMPLES", "TRIBUTOS DO SIMPLES", "DEDUCAO DO SIMPLES", "DEDUÇÃO DO SIMPLES"
    ]
    PALAVRAS_EXCLUSAO_SN = ["A RECOLHER", "A PAGAR", "PARCELAMENTO", "PROVISAO", "PROVISÃO"]

    PALAVRAS_CHAVE_ICMS = [
        "ICMS SOBRE VENDAS", "ICMS S/ VENDAS", "ICMS SOBRE AS VENDAS",
        "ICMS SOBRE FATURAMENTO", "ICMS S/ FATURAMENTO",
        "ICMS S/ PRODUTOS", "ICMS SOBRE PRODUTOS",
        "ICMS S/ MERCADORIAS", "ICMS SOBRE MERCADORIAS",
        "DEDUCAO DE ICMS", "DEDUÇÃO DE ICMS", "DEDUCOES DE ICMS", "DEDUÇÕES DE ICMS",
        "(-) ICMS SOBRE", "(-) ICMS S/", "(-) ICMS"
    ]
    PALAVRAS_EXCLUSAO_ICMS = [
        "A RECOLHER", "A PAGAR", "PARCELAMENTO", "PROVISAO", "PROVISÃO",
        "DIFAL", "DIFERENCIAL", "SUBSTITUICAO", "SUBSTITUIÇÃO", "RETIDO",
        "A RECUPERAR", "ESTORNO", "MULTA", "JUROS", "ANTECIPADO"
    ]

    PALAVRAS_CHAVE_ISS = [
        "ISS SOBRE SERVICOS", "ISS SOBRE SERVIÇOS",
        "ISS S/ SERVICOS", "ISS S/ SERVIÇOS",
        "ISSQN SOBRE SERVICOS", "ISSQN SOBRE SERVIÇOS",
        "ISSQN S/ SERVICOS", "ISSQN S/ SERVIÇOS",
        "ISS S/ FATURAMENTO", "ISS SOBRE FATURAMENTO",
        "ISSQN S/ FATURAMENTO", "ISSQN SOBRE FATURAMENTO",
        "DEDUCAO DE ISS", "DEDUÇÃO DE ISS", "DEDUCAO DE ISSQN", "DEDUÇÃO DE ISSQN",
        "(-) ISS SOBRE", "(-) ISS S/", "(-) ISS", "(-) ISSQN"
    ]
    PALAVRAS_EXCLUSAO_ISS = [
        "A RECOLHER", "A PAGAR", "PARCELAMENTO", "PROVISAO", "PROVISÃO",
        "RETIDO", "A RECUPERAR", "A COMPENSAR", "MULTA", "JUROS"
    ]

    @classmethod
    def extrair_tributos_consumo(cls, texto: str, fat_val: float) -> Dict[str, float]:
        """Extrai DAS, ICMS e ISSQN do texto do balancete e calcula a alíquota efetiva total."""
        res: Dict[str, float] = {}

        # 1. Busca Simples Nacional / DAS
        val_sn = cls._extrair_saldo_conta(texto, cls.PALAVRAS_CHAVE_SN, cls.PALAVRAS_EXCLUSAO_SN)
        if val_sn > 0:
            res["das_total_apurado"] = val_sn
            res["simples_nacional_recolhido"] = val_sn
            if fat_val > 0:
                aliq = round((val_sn / fat_val) * 100, 2)
                if 0 < aliq < 40:
                    res["aliquota_das_atual"] = aliq
                    res["aliquota_iss_atual"] = aliq
                    res["aliquota_efetiva_consumo_atual"] = aliq
                    res["origem_aliquota"] = "BALANCETE_DAS"
            return res

        # 2. Busca ICMS sobre Vendas / Produtos
        val_icms = cls._extrair_saldo_conta(texto, cls.PALAVRAS_CHAVE_ICMS, cls.PALAVRAS_EXCLUSAO_ICMS)

        # 3. Busca ISS / ISSQN sobre Serviços
        val_iss = cls._extrair_saldo_conta(texto, cls.PALAVRAS_CHAVE_ISS, cls.PALAVRAS_EXCLUSAO_ISS)

        # 4. Consolida Alíquotas Efetivas (ICMS + ISS)
        total_consumo = val_icms + val_iss
        if total_consumo > 0 and fat_val > 0:
            aliq_total = round((total_consumo / fat_val) * 100, 2)
            if 0 < aliq_total < 40:
                if val_icms > 0:
                    res["icms_total_apurado"] = val_icms
                    res["aliquota_icms_media_atual"] = round((val_icms / fat_val) * 100, 2)
                if val_iss > 0:
                    res["iss_total_apurado"] = val_iss
                    res["aliquota_iss_atual"] = round((val_iss / fat_val) * 100, 2)
                
                res["total_impostos_consumo"] = total_consumo
                res["aliquota_efetiva_consumo_atual"] = aliq_total
                res["origem_aliquota"] = "BALANCETE_ICMS_ISS"

                # Se a empresa tem só ICMS (indústria/comércio), o campo consolidado de alíquota efetiva reflete a carga total
                if "aliquota_iss_atual" not in res:
                    res["aliquota_iss_atual"] = aliq_total

        return res

    @classmethod
    def _extrair_saldo_conta(cls, texto: str, palavras_chave: List[str], palavras_exclusao: List[str]) -> float:
        """Varre linhas identificando a conta desejada e captura o saldo final devedor 'D'."""
        val_max = 0.0

        for linha in texto.split("\n"):
            linha_up = linha.upper()
            if not any(k in linha_up for k in palavras_chave):
                continue
            if any(exc in linha_up for exc in palavras_exclusao):
                continue

            # Prioriza saldo devedor 'D' (padrão contábil do balancete para despesas e deduções)
            m_d = re.findall(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})\s*D\b", linha_up)
            if m_d:
                candidato = parse_float_br(m_d[-1])
                if candidato > val_max:
                    val_max = candidato
            else:
                # Se não tem 'D' explícito, busca os números decimais e seleciona o último
                nums = re.findall(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})", linha_up)
                if nums:
                    validos = [parse_float_br(n) for n in nums if parse_float_br(n) > 0]
                    if validos:
                        candidato = validos[-1]
                        if candidato > val_max:
                            val_max = candidato

        return val_max
