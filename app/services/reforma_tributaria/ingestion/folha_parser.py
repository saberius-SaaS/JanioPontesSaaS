"""
Extrator especializado de resumos da folha de pagamento, pró-labore e encargos patronais.
"""
import re
from typing import Dict

from ._common import parse_float_br


def extrair_total_bloco_folha(bloco: str) -> float:
    """
    Extrai o total de proventos + encargos de um bloco mensal de folha.
    Prioridades:
    1. Custo Total da Empresa (já inclui salários e encargos patronais).
    2. Proventos + Encargos da Empresa (INSS patronal + FGTS + Terceiros/RAT).
    3. Total Geral da Folha / Total de Proventos.
    4. Base de Cálculo INSS / FGTS / Salários.
    5. Total Líquido.
    """
    # 1. Custo Total da Empresa
    m_custo = re.search(r"(?:Custo\s+Total(?:\s+da\s+Empresa)?|Total\s+Custo\s+Empresa)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", bloco, re.IGNORECASE)
    if m_custo:
        val = parse_float_br(m_custo.group(1))
        if val > 0:
            return val

    # 2. Total de Proventos / Total da Folha
    proventos = 0.0
    padroes_proventos = [
        r"Total\s+(?:Geral\s+)?(?:da\s+Folha|de\s+Proventos|Proventos|de\s+Vencimentos|Vencimentos)\s*[:|;,\t=]?\s*([R$\s\d.,]+)",
        r"Total\s+de\s+Sal[aá]rios\s*[:|;,\t=]?\s*([R$\s\d.,]+)",
        r"Sal[aá]rio\s+Base\s*[:|;,\t=]?\s*([R$\s\d.,]+)"
    ]
    for p in padroes_proventos:
        m = re.search(p, bloco, re.IGNORECASE)
        if m:
            val = parse_float_br(m.group(1))
            if val > proventos:
                proventos = val

    # 3. Encargos da Empresa (INSS Empresa, FGTS, RAT, Outras Entidades)
    encargos = 0.0
    padroes_encargos = [
        r"(?:Total\s+(?:Geral\s+)?(?:de\s+)?Encargos(?:\s+da\s+Empresa)?|Encargos\s+da\s+Empresa|Total\s+da\s+Guia\s+INSS)\s*[:|;,\t=]?\s*([R$\s\d.,]+)",
        r"Total\s+Empresa\s*[:|;,\t=]?\s*([R$\s\d.,]+)"
    ]
    for p in padroes_encargos:
        m = re.search(p, bloco, re.IGNORECASE)
        if m:
            val = parse_float_br(m.group(1))
            if val > encargos:
                encargos = val

    # Se encontrou encargos explícitos, soma com os proventos
    if proventos > 0 and encargos > 0:
        return proventos + encargos
    elif proventos > 0:
        return proventos

    # 4. Fallback: Base de Cálculo INSS ou FGTS
    m_base_inss = re.search(r"Base\s+(?:de\s+C[aá]lculo\s+)?INSS\s*[:|;,\t=]?\s*([R$\s\d.,]+)", bloco, re.IGNORECASE)
    if m_base_inss:
        val = parse_float_br(m_base_inss.group(1))
        if val > 0:
            return val

    m_base_fgts = re.search(r"Base\s+FGTS\s*[:|;,\t=]?\s*([R$\s\d.,]+)", bloco, re.IGNORECASE)
    if m_base_fgts:
        val = parse_float_br(m_base_fgts.group(1))
        if val > 0:
            return val

    # 5. Fallback: Total Líquido
    m_liq = re.search(r"Total\s+L[ií]quido\s*[:|;,\t=]?\s*([R$\s\d.,]+)", bloco, re.IGNORECASE)
    if m_liq:
        val = parse_float_br(m_liq.group(1))
        if val > 0:
            return val

    # 6. Fallback: Padrão com valor no início da linha (ex: "4.988,54Total:")
    m_antes = re.search(r"(?m)^\s*([\d.,]+)\s*Total\s*:", bloco, re.IGNORECASE)
    if m_antes:
        return parse_float_br(m_antes.group(1))

    return 0.0


def extrair_dados_folha(texto: str) -> Dict[str, float]:
    """
    Extrai despesas anuais com folha de pagamento, encargos e pró-labore.
    Suporta:
    1. Resumo consolidado do período no final do documento.
    2. Relatórios multi-competência / multi-mês (iteração e soma de todos os meses).
    3. Folha de mês avulso (anualização por 13.33).
    """
    valores: Dict[str, float] = {}
    if not texto:
        return valores

    # 1. Procura por resumo consolidado anual explícito no final do relatório
    padroes_consolidado_anual = [
        r"(?:Total\s+Geral\s+do\s+Per[ií]odo|Total\s+Consolidado|Acumulado\s+(?:do\s+Ano|do\s+Exerc[ií]cio|do\s+Per[ií]odo))\s*[:|;,\t=]?\s*([R$\s\d.,]+)",
        r"(?:Custo\s+Total\s+do\s+Per[ií]odo|Total\s+Anual\s+da\s+Folha)\s*[:|;,\t=]?\s*([R$\s\d.,]+)"
    ]
    for p in padroes_consolidado_anual:
        m = re.search(p, texto, re.IGNORECASE)
        if m:
            val = parse_float_br(m.group(1))
            if val > 0:
                valores["despesas_folha_salarios"] = round(val, 2)
                return valores

    # 2. Identificação de múltiplas competências (ex: 10/2025, 11/2025, ..., 09/2026)
    comps_encontradas = re.findall(
        r"(?:Compet[êe]ncia|M[êe]s/Ano|Folha\s+Mensal)\s*[:|;,\t=]?\s*(\d{2}/\d{4})",
        texto,
        re.IGNORECASE
    )
    comps_unicas = list(dict.fromkeys(comps_encontradas))

    if len(comps_unicas) > 1:
        padrao_divisao = r"(?=(?:Compet[êe]ncia|M[êe]s/Ano|Folha\s+Mensal)\s*[:|;,\t=]?\s*\d{2}/\d{4})"
        blocos = re.split(padrao_divisao, texto, flags=re.IGNORECASE)

        soma_competencias = 0.0
        meses_computados = 0

        for bloco in blocos:
            if not bloco.strip():
                continue
            m_comp = re.search(r"(?:Compet[êe]ncia|M[êe]s/Ano|Folha\s+Mensal)\s*[:|;,\t=]?\s*(\d{2}/\d{4})", bloco, re.IGNORECASE)
            if not m_comp:
                continue

            val_bloco = extrair_total_bloco_folha(bloco)
            if val_bloco > 0:
                soma_competencias += val_bloco
                meses_computados += 1

        if soma_competencias > 0:
            valores["despesas_folha_salarios"] = round(soma_competencias, 2)
            return valores

    # 3. Caso não tenha conseguido dividir por competências ou seja relatório de bloco único:
    total_folha = extrair_total_bloco_folha(texto)

    # 4. Anualização para folha declaradamente mensal de competência única
    is_mensal = bool(re.search(r"Folha\s+Mensal|Compet[êe]ncia\s*:\s*\d{2}/\d{4}", texto, re.IGNORECASE))
    is_periodo_longo = bool(re.search(r"(?:a|-|at[eé])\s*\d{2}/\d{4}|Anual|12\s*Meses|Exerc[ií]cio", texto, re.IGNORECASE))

    if total_folha > 0:
        if is_mensal and not is_periodo_longo:
            valores["despesas_folha_salarios"] = round(total_folha * 13.33, 2)
        else:
            valores["despesas_folha_salarios"] = round(total_folha, 2)
    return valores
