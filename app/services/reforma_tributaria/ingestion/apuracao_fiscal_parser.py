"""
Extrator especializado de relatórios fiscais auxiliares e sistemas externos:
- A10 Faturamento / Vendas (Mix B2B vs B2C)
- Jettax Entradas e Apuração Fiscal (Alíquotas de ICMS/ISS)
- Extrato do PGDAS-D (Receita acumulada, alíquota efetiva e recolhimento de DAS)
"""
import re
from typing import Dict

from ._common import parse_float_br


def extrair_dados_faturamento_a10(texto: str) -> Dict[str, float]:
    """Extrai faturamento e calcula estimativa de mix B2B vs B2C a partir de relatórios A10."""
    valores: Dict[str, float] = {}

    m_total = re.search(r"(?:Total\s+Geral\s+Vendas|Total\s+Faturado|Total\s+Geral)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
    if m_total:
        total_fat = parse_float_br(m_total.group(1))
        valores["faturamento_anual_total"] = total_fat

    m_pj = re.search(r"(?:Pessoas?\s+Jur[ií]dicas?|Vendas\s+PJ|B2B)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
    m_pf = re.search(r"(?:Pessoas?\s+F[ií]sicas?|Vendas\s+PF|B2C)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)

    if m_pj and m_pf:
        v_pj = parse_float_br(m_pj.group(1))
        v_pf = parse_float_br(m_pf.group(1))
        soma = v_pj + v_pf
        if soma > 0:
            p_b2b = round((v_pj / soma) * 100, 2)
            valores["percentual_b2b"] = p_b2b
            valores["percentual_b2c"] = round(100.0 - p_b2b, 2)
            valores["origem_b2b"] = "A10_AUDITADO"
    elif "CNPJ" in texto and "CPF" not in texto:
        valores["percentual_b2b"] = 80.0
        valores["percentual_b2c"] = 20.0
        valores["origem_b2b"] = "A10_AUDITADO"
    elif "percentual_b2b" in valores:
        valores["origem_b2b"] = "A10_AUDITADO"

    return valores


def extrair_dados_jettax_entradas(texto: str) -> Dict[str, float]:
    """Extrai compras de insumos e percentual estimado de fornecedores Simples da Jettax."""
    valores: Dict[str, float] = {}

    m_entradas = re.search(r"(?:Total\s+(?:Geral\s+)?das\s+Entradas|Total\s+Valor\s+Cont[aá]bil|Total\s+de\s+Compras)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
    if m_entradas:
        valores["compras_insumos_com_credito"] = parse_float_br(m_entradas.group(1))

    m_simples = re.search(r"(?:Fornecedores\s+Simples|Optantes\s+Simples)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
    if m_simples and m_entradas:
        v_simples = parse_float_br(m_simples.group(1))
        v_total = parse_float_br(m_entradas.group(1))
        if v_total > 0:
            valores["percentual_compras_simples"] = round((v_simples / v_total) * 100, 2)

    return valores


def extrair_dados_jettax_apuracao(texto: str) -> Dict[str, float]:
    """Extrai alíquotas médias apuradas de ISS e ICMS da Jettax."""
    valores: Dict[str, float] = {}
    m_iss = re.search(r"Al[ií]quota\s+(?:M[eé]dia\s+)?ISS\s*[:|;,\t=]?\s*([\d.,]+)\s*%", texto, re.IGNORECASE)
    if m_iss:
        valores["aliquota_iss_atual"] = parse_float_br(m_iss.group(1))

    m_icms = re.search(r"Al[ií]quota\s+(?:M[eé]dia\s+)?ICMS\s*[:|;,\t=]?\s*([\d.,]+)\s*%", texto, re.IGNORECASE)
    if m_icms:
        valores["aliquota_icms_media_atual"] = parse_float_br(m_icms.group(1))
    return valores


def extrair_dados_pgdas(texto: str) -> Dict[str, float]:
    """Extrai dados do extrato do PGDAS-D (Receita Bruta Acumulada, Serviços vs Comércio)."""
    valores: Dict[str, float] = {}

    m_rpa = re.search(r"Receita\s+Bruta\s+Acumulada\s+(?:nos\s+doze\s+meses\s+anteriores|RPA)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
    if m_rpa:
        valores["faturamento_anual_total"] = parse_float_br(m_rpa.group(1))

    m_serv = re.search(r"(?:Presta[çc][aã]o\s+de\s+Servi[çc]os|Anexo\s+III|Anexo\s+IV|Anexo\s+V)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
    if m_serv:
        valores["faturamento_servicos"] = parse_float_br(m_serv.group(1))

    m_com = re.search(r"(?:Com[eé]rcio|Ind[uú]stria|Anexo\s+I|Anexo\s+II)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
    if m_com:
        valores["faturamento_produtos"] = parse_float_br(m_com.group(1))

    # Alíquota efetiva apurada no PGDAS-D
    padroes_aliq = [
        r"Al[ií]quota\s+Efetiva\s*[:|;,\t=]?\s*([\d.,]+)\s*%",
        r"Al[ií]quota\s+(?:Total|do\s+Simples)\s*[:|;,\t=]?\s*([\d.,]+)\s*%",
        r"Al[ií]quota\s+Apurada\s*[:|;,\t=]?\s*([\d.,]+)\s*%"
    ]
    for p in padroes_aliq:
        m_aliq = re.search(p, texto, re.IGNORECASE)
        if m_aliq:
            a = parse_float_br(m_aliq.group(1))
            if 0 < a < 40:
                valores["aliquota_das_atual"] = a
                valores["aliquota_iss_atual"] = a
                break

    # Valor Devido do DAS apurado
    m_das = re.search(r"(?:Valor\s+do\s+DAS|Total\s+do\s+DAS|Valor\s+Devido\s+Simples|Total\s+Devido)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
    if m_das:
        v_das = parse_float_br(m_das.group(1))
        if v_das > 0:
            valores["das_total_apurado"] = v_das
            fat = valores.get("faturamento_anual_total", 0.0)
            if fat > 0 and "aliquota_das_atual" not in valores:
                a = round((v_das / fat) * 100, 2)
                if 0 < a < 40:
                    valores["aliquota_das_atual"] = a
                    valores["aliquota_iss_atual"] = a

    return valores
