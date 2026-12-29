"""
Motor de cálculo do Simples Nacional (LC 123/2006 — Anexos I a V).
Puro e determinístico: utiliza exclusivamente Decimal com arredondamento ROUND_HALF_UP.
"""
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple

from app.schemas.simples_apuracao import (
    SimplesCalculoInput,
    SimplesMemoriaItem,
)

# Cada faixa: (limite_superior_rbt12, aliquota_nominal, parcela_deduzir)
ANEXOS_LC123: Dict[str, List[Tuple[Decimal, Decimal, Decimal]]] = {
    "I": [
        (Decimal("180000.00"), Decimal("0.0400"), Decimal("0.00")),
        (Decimal("360000.00"), Decimal("0.0730"), Decimal("5940.00")),
        (Decimal("720000.00"), Decimal("0.0950"), Decimal("13860.00")),
        (Decimal("1800000.00"), Decimal("0.1070"), Decimal("22500.00")),
        (Decimal("3600000.00"), Decimal("0.1430"), Decimal("87300.00")),
        (Decimal("4800000.00"), Decimal("0.1900"), Decimal("378000.00")),
    ],
    "II": [
        (Decimal("180000.00"), Decimal("0.0450"), Decimal("0.00")),
        (Decimal("360000.00"), Decimal("0.0780"), Decimal("5940.00")),
        (Decimal("720000.00"), Decimal("0.1000"), Decimal("13860.00")),
        (Decimal("1800000.00"), Decimal("0.1120"), Decimal("22500.00")),
        (Decimal("3600000.00"), Decimal("0.1470"), Decimal("85500.00")),
        (Decimal("4800000.00"), Decimal("0.3000"), Decimal("720000.00")),
    ],
    "III": [
        (Decimal("180000.00"), Decimal("0.0600"), Decimal("0.00")),
        (Decimal("360000.00"), Decimal("0.1120"), Decimal("9360.00")),
        (Decimal("720000.00"), Decimal("0.1350"), Decimal("17640.00")),
        (Decimal("1800000.00"), Decimal("0.1600"), Decimal("35640.00")),
        (Decimal("3600000.00"), Decimal("0.2100"), Decimal("125640.00")),
        (Decimal("4800000.00"), Decimal("0.3300"), Decimal("648000.00")),
    ],
    "IV": [
        (Decimal("180000.00"), Decimal("0.0450"), Decimal("0.00")),
        (Decimal("360000.00"), Decimal("0.0900"), Decimal("8100.00")),
        (Decimal("720000.00"), Decimal("0.1020"), Decimal("12420.00")),
        (Decimal("1800000.00"), Decimal("0.1400"), Decimal("39780.00")),
        (Decimal("3600000.00"), Decimal("0.2200"), Decimal("183780.00")),
        (Decimal("4800000.00"), Decimal("0.3300"), Decimal("828000.00")),
    ],
    "V": [
        (Decimal("180000.00"), Decimal("0.1550"), Decimal("0.00")),
        (Decimal("360000.00"), Decimal("0.1800"), Decimal("4500.00")),
        (Decimal("720000.00"), Decimal("0.1950"), Decimal("9900.00")),
        (Decimal("1800000.00"), Decimal("0.2050"), Decimal("17100.00")),
        (Decimal("3600000.00"), Decimal("0.2300"), Decimal("62100.00")),
        (Decimal("4800000.00"), Decimal("0.3050"), Decimal("540000.00")),
    ],
}

_CENT = Decimal("0.01")
_QUATRO_CASAS = Decimal("0.0001")


def _q2(valor: Decimal) -> Decimal:
    return valor.quantize(_CENT, rounding=ROUND_HALF_UP)


def _q4(valor: Decimal) -> Decimal:
    return valor.quantize(_QUATRO_CASAS, rounding=ROUND_HALF_UP)


def calcular_fator_r(folha_12m: Decimal, rbt12: Decimal) -> Optional[Decimal]:
    """Calcula o Fator R (Folha 12m / RBT12). Retorna None se RBT12 <= 0."""
    if rbt12 <= 0:
        return None
    return _q4(folha_12m / rbt12)


def obter_faixa_simples(anexo: str, rbt12: Decimal) -> Tuple[int, Decimal, Decimal]:
    """Retorna (numero_faixa, aliquota_nominal, parcela_deduzir) para o anexo e RBT12."""
    faixas = ANEXOS_LC123.get(anexo.upper())
    if not faixas:
        raise ValueError(f"Anexo do Simples inválido: {anexo}")
    for idx, (limite, aliq, pd) in enumerate(faixas, start=1):
        if rbt12 <= limite:
            return idx, aliq, pd
    # Acima de 4,8M: retorna 6ª faixa (teto estourado é sinalizado pelo auditor)
    return 6, faixas[-1][1], faixas[-1][2]


def calcular_aliquota_efetiva(rbt12: Decimal, aliquota_nominal: Decimal, parcela_deduzir: Decimal) -> Decimal:
    """Fórmula LC 123/2006: ((RBT12 * AliqNom) - PD) / RBT12 sem arredondamento prévio."""
    if rbt12 <= 0:
        return aliquota_nominal
    efetiva = ((rbt12 * aliquota_nominal) - parcela_deduzir) / rbt12
    return max(Decimal("0"), efetiva)


def calcular_simples_nacional(dados: SimplesCalculoInput) -> Tuple[Decimal, Decimal, Optional[Decimal], Optional[str], List[SimplesMemoriaItem]]:
    """
    Calcula o DAS estimado e memória de cálculo para os itens de receita informados.
    Retorna: (receita_bruta_mes, das_calculado, fator_r, anexo_principal, itens_memoria).
    """
    fator_r = calcular_fator_r(dados.folha_12m, dados.rbt12)
    receita_total = Decimal("0.00")
    das_total = Decimal("0.00")
    itens_memoria: List[SimplesMemoriaItem] = []

    anexo_principal: Optional[str] = None
    maior_receita = Decimal("-1.00")

    for item in dados.itens_receita:
        anexo_orig = item.anexo.upper()
        anexo_aplicado = anexo_orig
        if item.sujeita_fator_r and fator_r is not None:
            anexo_aplicado = "III" if fator_r >= Decimal("0.2800") else "V"

        faixa, aliq_nom, pd = obter_faixa_simples(anexo_aplicado, dados.rbt12)
        if item.aliquota_efetiva_dominio is not None:
            aliq_efetiva = item.aliquota_efetiva_dominio
            das_item = _q2(item.das_dominio_item) if item.das_dominio_item is not None else _q2(item.receita_mes * aliq_efetiva)
            origem_calculo = "DOMINIO_Q14_SEGREGADA"
        else:
            aliq_efetiva = calcular_aliquota_efetiva(dados.rbt12, aliq_nom, pd)
            das_item = _q2(item.receita_mes * aliq_efetiva)
            origem_calculo = "LC123_CHEIA"

        receita_total += item.receita_mes
        das_total += das_item
        if item.receita_mes > maior_receita:
            maior_receita = item.receita_mes
            anexo_principal = anexo_aplicado

        itens_memoria.append(
            SimplesMemoriaItem(
                anexo_original=anexo_orig,
                anexo_aplicado=anexo_aplicado,
                receita_mes=_q2(item.receita_mes),
                faixa=faixa,
                aliquota_nominal=aliq_nom,
                parcela_deduzir=pd,
                aliquota_efetiva=_q4(aliq_efetiva),
                das_item=das_item,
                secao=item.secao,
                tabela=item.tabela,
                tipo_receita=item.tipo_receita,
                origem_calculo=origem_calculo,
            )
        )

    return _q2(receita_total), _q2(das_total), fator_r, anexo_principal, itens_memoria
