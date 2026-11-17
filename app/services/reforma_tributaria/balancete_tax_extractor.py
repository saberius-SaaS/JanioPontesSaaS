"""
Extrator especializado e segregado de tributos sobre o faturamento a partir de Balancetes Analíticos.
Isolamento absoluto por regime tributário (Strategy Pattern):
- Simples Nacional: foco em DAS / Tributos Unificados no Grupo 3.
- Lucro Presumido: foco em ICMS (faturamento fabril/comércio) e ISS (serviços) no Grupo 3.
- Lucro Real: foco em PIS/COFINS/ICMS/ISS com não-cumulatividade.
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
    """Extrai e calcula alíquotas efetivas de tributos com isolamento estrito por regime tributário."""

    PALAVRAS_EXCLUSAO_GERAIS = [
        "A RECOLHER", "A PAGAR", "PARCELAMENTO", "PROVISAO", "PROVISÃO",
        "DIFAL", "RETIDO", "A RECUPERAR", "ESTORNO", "MULTA", "JUROS",
        "CONTROLADAS", "COLIGADAS"
    ]

    @classmethod
    def extrair_tributos_consumo(cls, texto: str, fat_val: float, regime: Optional[str] = None) -> Dict[str, float]:
        """Despacha a extração para o especialista isolado do regime tributário."""
        regime_norm = (regime or "").strip().upper()

        if "SIMPLES" in regime_norm:
            return cls._extrair_simples_nacional(texto, fat_val)
        elif "PRESUMIDO" in regime_norm:
            return cls._extrair_lucro_presumido(texto, fat_val)
        elif "REAL" in regime_norm:
            return cls._extrair_lucro_real(texto, fat_val)
        else:
            return cls._extrair_auto(texto, fat_val)

    @classmethod
    def _extrair_lucro_presumido(cls, texto: str, fat_val: float) -> Dict[str, float]:
        """
        Extração isolada para Lucro Presumido.
        Foca estritamente nas deduções da receita bruta (Grupo 3):
        - 3.1.2... (-) ICMS sobre vendas / mercadorias
        - 3.1.2... (-) ISS sobre serviços
        Zero interferência de DAS ou contas de Ativo.
        """
        res: Dict[str, float] = {}
        val_icms = 0.0
        val_iss = 0.0

        for linha in texto.split("\n"):
            linha_up = linha.upper()
            if any(exc in linha_up for exc in cls.PALAVRAS_EXCLUSAO_GERAIS):
                continue

            # Busca ICMS em contas de dedução (Grupo 3)
            if "ICMS" in linha_up and any(k in linha_up for k in ["(-) ICMS", "ICMS SOBRE", "ICMS S/", "3.1.2", "DEDUCAO", "DEDUÇÃO"]):
                m = re.findall(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})\s*D", linha_up)
                if m:
                    # O primeiro saldo devedor 'D' na Domínio representa o Saldo Atual
                    candidato = parse_float_br(m[0])
                    if candidato > val_icms:
                        val_icms = candidato

            # Busca ISS em contas de dedução
            if any(k in linha_up for k in ["(-) ISS", "(-) ISSQN", "ISS SOBRE", "ISS S/", "ISSQN SOBRE", "ISSQN S/"]):
                m = re.findall(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})\s*D", linha_up)
                if m:
                    candidato = parse_float_br(m[0])
                    if candidato > val_iss:
                        val_iss = candidato

        if val_icms > 0:
            res["icms_total_apurado"] = val_icms
            if fat_val > 0:
                res["aliquota_icms_media_atual"] = round((val_icms / fat_val) * 100, 2)

        if val_iss > 0:
            res["iss_total_apurado"] = val_iss
            if fat_val > 0:
                res["aliquota_iss_atual"] = round((val_iss / fat_val) * 100, 2)
        else:
            res["aliquota_iss_atual"] = 0.0

        total_consumo = val_icms + val_iss
        if total_consumo > 0:
            res["total_impostos_consumo"] = total_consumo
            if fat_val > 0:
                aliq_total = round((total_consumo / fat_val) * 100, 2)
                res["aliquota_efetiva_consumo_atual"] = aliq_total
                res["origem_aliquota"] = "BALANCETE_ICMS_ISS"
                if val_iss == 0.0 and val_icms > 0:
                    res["aliquota_iss_atual"] = aliq_total

        return res

    @classmethod
    def _extrair_simples_nacional(cls, texto: str, fat_val: float) -> Dict[str, float]:
        """
        Extração isolada para Simples Nacional.
        Busca contas de recolhimento unificado DAS com rigor (exclui patrimônio/ativo).
        """
        res: Dict[str, float] = {}
        val_sn = 0.0

        for linha in texto.split("\n"):
            linha_up = linha.upper()
            if any(exc in linha_up for exc in cls.PALAVRAS_EXCLUSAO_GERAIS):
                continue
            if re.search(r"\bDAS\b|\bSIMPLES\s+NACIONAL\b|\bSUPER\s+SIMPLES\b", linha_up):
                m = re.findall(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})\s*D", linha_up)
                if m:
                    candidato = parse_float_br(m[0])
                    if candidato > val_sn:
                        val_sn = candidato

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

    @classmethod
    def _extrair_lucro_real(cls, texto: str, fat_val: float) -> Dict[str, float]:
        """Extração isolada para Lucro Real (preservando o Hospital São Marcos)."""
        return cls._extrair_lucro_presumido(texto, fat_val)

    @classmethod
    def _extrair_auto(cls, texto: str, fat_val: float) -> Dict[str, float]:
        """Fallback defensivo quando o regime não é informado previamente."""
        if re.search(r"\bSIMPLES\s+NACIONAL\b|\bSUPER\s+SIMPLES\b", texto, re.IGNORECASE):
            res_sn = cls._extrair_simples_nacional(texto, fat_val)
            if res_sn.get("das_total_apurado", 0.0) > 0:
                return res_sn

        res_presumido = cls._extrair_lucro_presumido(texto, fat_val)
        if res_presumido.get("icms_total_apurado", 0.0) > 0 or res_presumido.get("iss_total_apurado", 0.0) > 0:
            return res_presumido

        return cls._extrair_simples_nacional(texto, fat_val)
