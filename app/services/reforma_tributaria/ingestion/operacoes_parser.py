"""
Extrator especializado de relatórios fiscais operacionais do Domínio Sistemas:
- Acompanhamento de Saídas (Mercadorias, ICMS e mix B2B/B2C)
- Acompanhamento de Entradas (Compras, Matérias-Primas e Insumos)
- Acompanhamento de Serviços (Serviços Prestados, ISS e mix B2B/B2C por nota fiscal)
"""
import re
from typing import Dict

from ._common import parse_float_br


def extrair_dados_dominio_saidas(texto: str) -> Dict[str, float]:
    """
    Extrai faturamento de produtos/mercadorias, ICMS destacado e apura
    o mix B2B vs B2C nota a nota a partir do relatório
    'Acompanhamento de Saídas' do Domínio Sistemas.
    """
    valores: Dict[str, float] = {}
    if not texto:
        return valores

    # 1. Total Geral de Saídas
    fat_produtos = 0.0
    icms_destacado = 0.0
    base_icms = 0.0

    idx_tg = texto.upper().find("TOTAL GERAL")
    if idx_tg != -1:
        bloco_tg = texto[idx_tg:idx_tg + 1500]
        # No Domínio Saídas: após 'ICMS' vem o Valor Contábil Total
        m_icms_tg = re.search(r"ICMS\s+([\d.,]+)", bloco_tg, re.IGNORECASE)
        if m_icms_tg:
            fat_produtos = parse_float_br(m_icms_tg.group(1))

        m_det = re.search(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})([\d]{1,3}(?:\.[\d]{3})*,\d{2})\s*ICMS", bloco_tg)
        if m_det:
            icms_destacado = parse_float_br(m_det.group(1))
            base_icms = parse_float_br(m_det.group(2))
        else:
            m_det_unico = re.search(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})\s*ICMS", bloco_tg)
            if m_det_unico:
                icms_destacado = parse_float_br(m_det_unico.group(1))
    else:
        m_tot = re.search(r"(?:Total\s+Geral\s+das\s+Sa[ií]das|Total\s+Geral\s+Sa[ií]das)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        if m_tot:
            fat_produtos = parse_float_br(m_tot.group(1))

    if fat_produtos > 0:
        valores["faturamento_produtos"] = fat_produtos
        valores["faturamento_anual_total"] = fat_produtos

    if icms_destacado > 0 and fat_produtos > 0:
        aliq = round((icms_destacado / fat_produtos) * 100, 2)
        if 0 < aliq < 35:
            valores["aliquota_icms_media_atual"] = aliq
            valores["icms_total_apurado"] = icms_destacado

    # 2. Varredura nota a nota de CNPJ (B2B) vs CPF (B2C)
    cnpj_regex = re.compile(r"(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})")
    cpf_regex = re.compile(r"(\d{3}\.\d{3}\.\d{3}-\d{2})")
    m_emitente = re.search(r"CNPJ:\s*[:|;,\t=]?\s*(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})", texto, re.IGNORECASE)
    cnpj_emitente = m_emitente.group(1) if m_emitente else None

    total_pj = 0.0
    total_pf = 0.0

    for line in texto.split("\n"):
        line_up = line.upper()
        if "TOTAL GERAL" in line_up or "TOTAL CLIENTE" in line_up or "ACOMPANHAMENTO DE SA" in line_up:
            continue

        cnpjs = cnpj_regex.findall(line)
        cpfs = cpf_regex.findall(line)
        if cnpj_emitente:
            cnpjs = [c for c in cnpjs if c != cnpj_emitente]

        if not cnpjs and not cpfs:
            continue

        nums = [parse_float_br(n) for n in re.findall(r"\b\d{1,3}(?:\.\d{3})*,\d{2}\b", line)]
        if nums:
            val = max(nums)
            if cnpjs:
                total_pj += val
            else:
                total_pf += val

    soma = total_pj + total_pf
    if soma > 0:
        p_b2b = round((total_pj / soma) * 100, 2)
        p_b2c = round(100.0 - p_b2b, 2)
        valores["percentual_b2b"] = p_b2b
        valores["percentual_b2c"] = p_b2c
        valores["origem_b2b"] = "DOMINIO_SAIDAS_AUDITADO"
        valores["total_faturamento_pj"] = round(total_pj, 2)
        valores["total_faturamento_pf"] = round(total_pf, 2)

    return valores


def extrair_dados_dominio_entradas(texto: str) -> Dict[str, float]:
    """
    Extrai compras de insumos e matérias-primas a partir do relatório
    'Acompanhamento de Entradas' do Domínio Sistemas.
    """
    valores: Dict[str, float] = {}
    if not texto:
        return valores

    val_entradas = 0.0
    idx_tg = texto.upper().find("TOTAL GERAL")
    if idx_tg != -1:
        bloco_tg = texto[idx_tg:idx_tg + 1500]
        # No Domínio Entradas, o Valor Contábil vem imediatamente antes de 'ICMS'
        m_e1 = re.search(r"(?:,\d{2}|\s|^)([\d]{1,3}(?:\.[\d]{3})*,\d{2})\s*ICMS", bloco_tg)
        if m_e1:
            val_entradas = parse_float_br(m_e1.group(1))

        m_e_depois = re.search(r"ICMS\s+([\d.,]+)", bloco_tg)
        if m_e_depois:
            v_depois = parse_float_br(m_e_depois.group(1))
            if v_depois > val_entradas:
                val_entradas = v_depois

    if val_entradas == 0.0:
        m_tot = re.search(r"(?:Total\s+Geral\s+das\s+Entradas|Total\s+Geral\s+Entradas|Total\s+de\s+Compras)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        if m_tot:
            val_entradas = parse_float_br(m_tot.group(1))

    if val_entradas > 0:
        valores["compras_insumos_com_credito"] = val_entradas

    return valores


def extrair_dados_dominio_servicos(texto: str) -> Dict[str, float]:
    """
    Extrai faturamento e apura com exatidão o mix B2B vs B2C a partir do relatório
    'Acompanhamento de Serviços' do sistema Domínio.
    Executa apuração estrita linha a linha por notas fiscais emitidas,
    descartando somatórias intermediárias ('Total Cliente') para evitar duplicação.
    """
    valores: Dict[str, float] = {}
    if not texto:
        return valores

    # 1. CNPJ do emitente no cabeçalho
    m_emitente = re.search(r"CNPJ:\s*[:|;,\t=]?\s*(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})", texto, re.IGNORECASE)
    cnpj_emitente = m_emitente.group(1) if m_emitente else None

    # 2. Total Geral de Serviços (ISS) do rodapé
    fat_servicos = 0.0
    idx_tg = texto.upper().find("TOTAL GERAL")
    if idx_tg != -1:
        bloco_tg = texto[idx_tg:idx_tg + 1200]
        m_iss_tg = re.search(r"ISS\s+([\d.,]+)", bloco_tg, re.IGNORECASE)
        if m_iss_tg:
            fat_servicos = parse_float_br(m_iss_tg.group(1))
        if fat_servicos == 0.0:
            nums_tg = [parse_float_br(n) for n in re.findall(r"\b\d{1,3}(?:\.\d{3})*,\d{2}\b", bloco_tg)]
            if nums_tg:
                fat_servicos = max(nums_tg)

    # 3. Apuração estrita linha a linha por notas fiscais individuais
    total_pj = 0.0
    total_pf = 0.0

    cnpj_regex = re.compile(r"(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})")
    cpf_regex = re.compile(r"(\d{3}\.\d{3}\.\d{3}-\d{2})")
    # Padrão da linha da nota: após UF (2 letras) vem o Valor Contábil seguido por tributos
    nota_pattern = re.compile(r"\b([A-Z]{2})\s+([\d.,]+)\s+[\d.,]+\s+[\d.,]+\s+[\d.,]*\s*(?:ISS|IRRF|PIS|COFINS|CSOC)", re.IGNORECASE)

    for line in texto.split("\n"):
        line_up = line.upper()
        if "TOTAL GERAL" in line_up or "TOTAL CLIENTE" in line_up or "ACOMPANHAMENTO DE SERVI" in line_up:
            continue

        cnpjs = cnpj_regex.findall(line)
        cpfs = cpf_regex.findall(line)

        if cnpj_emitente:
            cnpjs = [c for c in cnpjs if c != cnpj_emitente]

        # Caso especial: Tomador estrangeiro (UF EX) sem CPF/CNPJ
        if not cnpjs and not cpfs:
            m_ex = re.search(r"\bEX\s+([\d.,]+)", line)
            if m_ex:
                total_pf += parse_float_br(m_ex.group(1))
            continue

        # Extrai o valor contábil da nota fiscal
        m = nota_pattern.search(line)
        if m:
            val = parse_float_br(m.group(2))
            if cnpjs:
                total_pj += val
            else:
                total_pf += val
        else:
            # Fallback
            m_uf = re.search(r"\b([A-Z]{2})\s+([\d]{1,3}(?:\.[\d]{3})*,\d{2})", line)
            if m_uf:
                val = parse_float_br(m_uf.group(2))
                if cnpjs:
                    total_pj += val
                else:
                    total_pf += val

    soma_notas = total_pj + total_pf
    if fat_servicos == 0.0 and soma_notas > 0:
        fat_servicos = soma_notas

    if soma_notas > 0:
        p_b2b = round((total_pj / soma_notas) * 100, 2)
        p_b2c = round(100.0 - p_b2b, 2)
    else:
        p_b2b = 50.0
        p_b2c = 50.0

    valores["faturamento_servicos"] = fat_servicos
    valores["faturamento_anual_total"] = fat_servicos
    valores["percentual_b2b"] = p_b2b
    valores["percentual_b2c"] = p_b2c
    valores["total_faturamento_pj"] = round(total_pj, 2)
    valores["total_faturamento_pf"] = round(total_pf, 2)
    valores["origem_b2b"] = "DOMINIO_SERVICOS_AUDITADO"

    return valores
