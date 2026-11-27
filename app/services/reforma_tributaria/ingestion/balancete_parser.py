"""
Extrator especializado de contas contábeis, receitas e custos a partir de Balancetes Analíticos.
"""
import re
from typing import Dict, List, Optional

from app.services.reforma_tributaria.balancete_tax_extractor import BalanceteTaxExtractor
from ._common import parse_float_br


def extrair_dados_balancete(texto: str, regime: Optional[str] = None) -> Dict[str, float]:
    """Extrai contas de receitas, custos e despesas operacionais do Balancete Analítico."""
    valores: Dict[str, float] = {}

    # 1. Receita Bruta / Serviços (Saldo credor C - ignora deduções/abatimentos/devoluções)
    candidatos_c: List[float] = []
    candidatos_gerais: List[float] = []
    palavras_exclusao = ["DEDUC", "DEDUÇ", "ABATIMENT", "DEVOLUC", "DEVOLUÇ", "IMPOSTOS INCIDENTES", "(-)"]
    palavras_receita = [
        "RECEITA BRUTA", "RECEITAS BRUTAS", "RECEITAS OPERACIONAIS BRUTAS",
        "RECEITA OPERACIONAL BRUTA", "RECEITA DE SERVICOS", "RECEITA DE SERVIÇOS",
        "PRESTACAO DE SERVICOS", "PRESTAÇÃO DE SERVIÇOS", "SERVICOS PRESTADOS",
        "SERVIÇOS PRESTADOS", "RECEITA OPERACIONAL", "RECEITAS OPERACIONAIS", "VENDA DE PRODUTOS"
    ]

    for linha in texto.split("\n"):
        linha_up = linha.upper()
        if any(exc in linha_up for exc in palavras_exclusao):
            continue
        if any(rec in linha_up for rec in palavras_receita):
            m_c = re.findall(r"([\d.,]+)\s*C", linha_up)
            for v_str in m_c:
                v = parse_float_br(v_str)
                if v > 0:
                    candidatos_c.append(v)
            if not m_c and not re.search(r"[\d.,]+\s*D", linha_up):
                for v_str in re.findall(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})", linha_up):
                    v = parse_float_br(v_str)
                    if v > 0:
                        candidatos_gerais.append(v)

    fat = max(candidatos_c) if candidatos_c else (max(candidatos_gerais) if candidatos_gerais else 0.0)
    if fat == 0.0:
        m_rec = re.search(r"(?<!DEDUÇÕES DA )(?<!DEDUCOES DA )RECEITA\s+BRUTA\s*\d*\s*[\d.]*\s*([\d.,]+)C", texto, re.IGNORECASE)
        if m_rec:
            fat = parse_float_br(m_rec.group(1))

    if fat > 0:
        valores["faturamento_anual_total"] = fat
        if re.search(r"VENDA\s+DE\s+PRODUTOS|MERCADORIA|FABRICAC|FABRICAÇ", texto, re.IGNORECASE):
            valores["faturamento_produtos"] = fat
            valores["faturamento_servicos"] = 0.0
        else:
            valores["faturamento_servicos"] = fat

    # 2. Custos dos Serviços Prestados
    m_custo = re.search(r"CUSTOS\s+DOS\s+SERVI[ÇC]OS\s+PRESTADOS\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]", texto, re.IGNORECASE)
    if not m_custo:
        m_custo = re.search(r"(?:Total\s+de\s+Custos\s+e\s+Despesas|Despesas\s+Operacionais)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
    if m_custo:
        valores["compras_insumos_com_credito"] = parse_float_br(m_custo.group(1))

    # 3. Despesas com Pessoal
    for p in [
        r"DESPESAS\s+(?:COM|DE)\s+PESSOAL\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]",
        r"PESSOAL\s+E\s+ENCARGOS\s+SOCIAIS\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]",
        r"ORDENADOS\s+E\s+SAL[AÁ]RIOS\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]",
        r"REMUNERA[ÇC][AÃ]O\s+A\s+EMPREGADOS\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]",
        r"CUSTOS?\s+COM\s+PESSOAL\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]",
        r"PESSOAL\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]"
    ]:
        m_pes = re.search(p, texto, re.IGNORECASE)
        if m_pes:
            valores["despesas_folha_salarios"] = parse_float_br(m_pes.group(1))
            break

    # 4. Total de Custos e Despesas (Conta Sintética 4) e Despesas Operacionais (Conta 4.2 / Analítica)
    desp_op_max = 0.0
    total_desp_balancete = 0.0

    # Regex para a Conta 4 Mestre (Total de Despesas / Custos):
    # Detecta "DESPESA / CUSTOS", "DESPESAS / CUSTOS", "4 DESPESA / CUSTOS", "CUSTOS E DESPESAS OPERACIONAIS", etc.
    regex_total_conta_4 = re.compile(
        r"(?:DESPESAS?\s*[/eE\\–-]\s*CUSTOS?|CUSTOS?\s*[/eE\\–-]\s*DESPESAS?|"
        r"TOTAL\s+DE\s+CUSTOS?\s+E\s+DESPESAS?|TOTAL\s+DE\s+DESPESAS?\s+E\s+CUSTOS?|"
        r"CUSTOS?\s+E\s+DESPESAS?\s+OPERACIONAIS|TOTAL\s+DAS\s+DESPESAS|"
        r"(?:^|\s)4\s*[-–.]?\s+DESPESAS?|(?:^|\s)4\s*[-–.]?\s+CUSTOS?|"
        r"\b4(?:\.0+)?\s+[-–.]?\s*(?:DESPESA|CUSTO)|"
        r"\b4\b.*(?:DESPESA\s*[/eE\\–-]\s*CUSTO|CUSTO\s*[/eE\\–-]\s*DESPESA))",
        re.IGNORECASE
    )

    for linha in texto.split("\n"):
        linha_up = linha.upper()
        # Não captura subcontas analíticas (ex.: 4.1 ou 4.2) como sendo a conta 4 mestre
        if regex_total_conta_4.search(linha_up) and not re.search(r"\b4\.[1-9]", linha_up):
            m_tot = re.findall(r"([\d.,]+)\s*D", linha_up)
            for v_str in m_tot:
                v = parse_float_br(v_str)
                if v > total_desp_balancete:
                    total_desp_balancete = v
            if not m_tot:
                for v_str in re.findall(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})", linha_up):
                    v = parse_float_br(v_str)
                    if v > total_desp_balancete:
                        total_desp_balancete = v

        if "DESPESAS OPERACIONAIS" in linha_up or "DESPESAS ADMINISTRATIVAS" in linha_up or "DESPESAS GERAIS" in linha_up:
            m_desp = re.findall(r"([\d.,]+)\s*D", linha_up)
            for v_str in m_desp:
                v = parse_float_br(v_str)
                if v > desp_op_max:
                    desp_op_max = v

    # Fallback caso a conta 4 mestre esteja em formato contínuo sem quebras de linha
    if total_desp_balancete == 0.0:
        m_tot_fb = re.search(
            r"(?:DESPESAS?\s*[/eE\\–-]\s*CUSTOS?|CUSTOS?\s*[/eE\\–-]\s*DESPESAS?)\s*[:|;,\t=]?\s*[\d.]*\s*([\d.,]+)\s*[CD]?",
            texto,
            re.IGNORECASE
        )
        if m_tot_fb:
            total_desp_balancete = parse_float_br(m_tot_fb.group(1))

    if total_desp_balancete > 0:
        valores["total_despesas_balancete"] = total_desp_balancete

    if desp_op_max > 0:
        valores["despesas_operacionais"] = desp_op_max

    # 5. Prejuízos Fiscais / Contábeis Acumulados de Anos Anteriores (Patrimônio Líquido - Débito D)
    prej_acumulado_max = 0.0
    for linha in texto.split("\n"):
        linha_up = linha.upper()
        if ("PREJU" in linha_up and ("ACUMULAD" in linha_up or "ANTERIOR" in linha_up)) or "LUCROS OU PREJU" in linha_up:
            m_prej = re.findall(r"([\d.,]+)\s*D", linha_up)
            for v_str in m_prej:
                v = parse_float_br(v_str)
                if v > prej_acumulado_max:
                    prej_acumulado_max = v
    if prej_acumulado_max > 0:
        valores["prejuizo_acumulado_anterior"] = prej_acumulado_max

    # 6. Resultado do Exercício / Lucro Líquido Contábil Apurado
    res_exercicio_max = 0.0
    for linha in texto.split("\n"):
        linha_up = linha.upper()
        if ("RESULTADO DO EXERC" in linha_up or "APURA" in linha_up and "RESULTADO" in linha_up) or "LUCRO L" in linha_up:
            for v_str in re.findall(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})", linha_up):
                v = parse_float_br(v_str)
                if v > res_exercicio_max:
                    res_exercicio_max = v
    if res_exercicio_max > 0:
        valores["lucro_liquido_contabil"] = res_exercicio_max

    # 7. Apuração de Tributos de Consumo Segregada por Regime (DAS / ICMS / ISS / Alíquota Efetiva)
    dados_tributos = BalanceteTaxExtractor.extrair_tributos_consumo(texto, fat, regime=regime)
    valores.update(dados_tributos)

    return valores
