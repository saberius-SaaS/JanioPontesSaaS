"""
Extrator especializado de contas de receitas, custos e deduções a partir da DRE Analítica.
"""
import re
from typing import Dict

from ._common import parse_float_br


def extrair_dados_dre(texto: str) -> Dict[str, float]:
    """Extrai Receita Bruta, Serviços, Produtos, Custos/Insumos e Folha da DRE Analítica."""
    valores: Dict[str, float] = {}

    # 1. Receita Bruta: prioriza padrão direto "Receita Bruta: R$ 3.200.000,00"
    m_rec_depois = re.search(r"RECEITA\s+(?:OPERACIONAL\s+)?BRUTA\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
    fat_total = parse_float_br(m_rec_depois.group(1)) if m_rec_depois else 0.0

    # Se não encontrou, busca valor no início da mesma linha (ex: "1.972.536,65TOTAL RECEITA BRUTA")
    if fat_total == 0.0:
        m_rec_antes = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*(?:TOTAL\s+)?RECEITA\s+(?:OPERACIONAL\s+)?BRUTA", texto, re.IGNORECASE)
        if m_rec_antes:
            fat_total = parse_float_br(m_rec_antes.group(1))

    if fat_total > 0:
        valores["faturamento_anual_total"] = fat_total

    # 2. Serviços Prestados
    m_serv_depois = re.search(r"(?:Receita\s+de\s+|Prestação\s+de\s+)?Servi[çc]os\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
    serv_total = parse_float_br(m_serv_depois.group(1)) if m_serv_depois else 0.0
    if serv_total == 0.0:
        m_serv_antes = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*(?:SERVICOS\s+PRESTADOS|PRESTACAO\s+DE\s+SERVICOS)", texto, re.IGNORECASE)
        if m_serv_antes:
            serv_total = parse_float_br(m_serv_antes.group(1))
    if serv_total > 0:
        valores["faturamento_servicos"] = serv_total
    elif fat_total > 0 and ("SERVICOS" in texto.upper() or "SERVIÇOS" in texto.upper()):
        valores["faturamento_servicos"] = fat_total

    # 3. Comércio / Produtos
    m_prod_depois = re.search(r"(?:Venda\s+de\s+|Com[eé]rcio\s+de\s+)?(?:Mercadorias|Produtos)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
    prod_total = parse_float_br(m_prod_depois.group(1)) if m_prod_depois else 0.0
    if prod_total == 0.0:
        m_prod_antes = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*(?:VENDA\s+DE\s+MERCADORIAS|COMERCIO|PRODUTOS)", texto, re.IGNORECASE)
        if m_prod_antes:
            prod_total = parse_float_br(m_prod_antes.group(1))
    if prod_total > 0:
        valores["faturamento_produtos"] = prod_total

    # 4. Custos e Insumos
    m_custo_depois = re.search(r"(?:Custo\s+das\s+Mercadorias|Custo\s+dos\s+Servi[çc]os|Insumos\s+e\s+Mat[eé]rias\s+Primas)\s*[:|;,\t=]?\s*\(?([\d.,]+)\)?", texto, re.IGNORECASE)
    custo_total = parse_float_br(m_custo_depois.group(1)) if m_custo_depois else 0.0
    if custo_total == 0.0:
        m_custo_antes = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*(?:TOTAL\s+)?(?:CUSTO(?:S)?\s+DOS\s+SERVI[ÇC]OS|CUSTO(?:S)?\s+DAS\s+MERCADORIAS|CUSTO\b)", texto, re.IGNORECASE)
        if m_custo_antes:
            custo_total = parse_float_br(m_custo_antes.group(1))
    if custo_total > 0:
        valores["compras_insumos_com_credito"] = custo_total

    # 5. Despesas com Pessoal / Folha
    m_pes_depois = re.search(r"DESPESAS\s+COM\s+PESSOAL\s*[:|;,\t=]?\s*\(?([\d.,]+)\)?", texto, re.IGNORECASE)
    pes_total = parse_float_br(m_pes_depois.group(1)) if m_pes_depois else 0.0
    if pes_total == 0.0:
        m_pes_antes = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*DESPESAS\s+COM\s+PESSOAL", texto, re.IGNORECASE)
        if m_pes_antes:
            pes_total = parse_float_br(m_pes_antes.group(1))
    if pes_total > 0:
        valores["despesas_folha_salarios"] = pes_total
    else:
        m_prev = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*(?:\([0-9.,]+\))?\s*PREVIDENCIA\s+E\s+SEGUROS", texto, re.IGNORECASE)
        m_sal = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*SAL[AÁ]RIOS\s+E\s+ORDENADOS", texto, re.IGNORECASE)
        if m_prev:
            valores["despesas_folha_salarios"] = parse_float_br(m_prev.group(1))
        elif m_sal:
            valores["despesas_folha_salarios"] = parse_float_br(m_sal.group(1))

    # 6. Alíquota Efetiva do Simples Nacional a partir das deduções declaradas na DRE
    m_sn = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*(?:\([0-9.,]+\))?\s*\(-?\)?\s*SIMPLES\s+NACIONAL", texto, re.IGNORECASE)
    if not m_sn:
        m_sn = re.search(r"SIMPLES\s+NACIONAL\s*[:|;,\t=]?\s*\(?([\d.,]+)\)?", texto, re.IGNORECASE)
    if m_sn and fat_total > 0:
        val_sn = parse_float_br(m_sn.group(1))
        aliq = round((val_sn / fat_total) * 100, 2)
        if 0 < aliq < 40:
            valores["aliquota_iss_atual"] = aliq

    return valores
