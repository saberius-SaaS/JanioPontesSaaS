"""
Componentes de análise comparativa de carga tributária, sensibilidade de créditos e B2B do parecer em PDF.
"""
from typing import Dict, Any, Optional, List, Tuple
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import Table, TableStyle, Paragraph, Spacer, KeepTogether

from .styles import (
    COR_PRIMARIA, COR_DESTAQUE, COR_SUAVE, COR_BORDA, COR_VERDE, COR_ALERTA, format_br
)


def build_quadro_comparativo(
    resultado_apuracao: Dict[str, Any],
    regime_atual: str,
    periodo_referencia: Optional[str],
    estilos: Dict[str, Any]
) -> Tuple[List, float]:
    """Monta o quadro comparativo de impacto tributário (Vigente vs Novo Sistema)."""
    elements = []
    elements.append(Paragraph("1. DIAGNÓSTICO COMPARATIVO DE IMPACTO TRIBUTÁRIO", estilos['secao']))

    resumo = resultado_apuracao.get("resumo", {})
    tributo_atual = float(resumo.get("tributo_atual_anual", 0.0))
    tributo_futuro = float(resumo.get("tributo_futuro_anual", 0.0))
    delta_nominal = float(resumo.get("variacao_nominal_anual", 0.0))
    delta_perc = float(resumo.get("variacao_percentual_imposto", 0.0))

    cor_delta = COR_ALERTA if delta_nominal > 0 else COR_VERDE
    sinal_delta = "+" if delta_nominal > 0 else ""

    periodo_ref = (
        periodo_referencia
        or resultado_apuracao.get("periodo_referencia")
        or resultado_apuracao.get("competencia_base")
        or resultado_apuracao.get("resumo", {}).get("periodo_referencia")
        or resultado_apuracao.get("resumo", {}).get("competencia_base")
        or "12 Meses Acumulados"
    )

    is_simples_regime = "SIMPLES" in regime_atual.upper() or resumo.get("is_simples", False)

    if is_simples_regime:
        das_global = float(resumo.get("das_total_vigente") or tributo_atual)
        fat_anual = float(resumo.get("faturamento_anual", 0.0)) or 1.0
        consumo_vigente = float(resumo.get("tributos_consumo_vigente") or (das_global * 0.5355))
        renda_cpp_vigente = float(resumo.get("tributos_renda_cpp_vigente") or (das_global - consumo_vigente))
        aliq_global = (das_global / fat_anual) * 100.0

        custo_misto_total = float(resumo.get("custo_futuro_simples_misto") or (tributo_futuro + renda_cpp_vigente))
        aliq_misto_total = (custo_misto_total / fat_anual) * 100.0
        delta_misto_nominal = custo_misto_total - das_global
        delta_misto_perc = (delta_misto_nominal / das_global * 100.0) if das_global > 0 else 0.0

        cor_delta_misto = COR_ALERTA if delta_misto_nominal > 0 else COR_VERDE
        sinal_misto = "+" if delta_misto_nominal > 0 else ""

        dados_comparativo = [
            [
                Paragraph("Cenário", estilos['tabela_th']),
                Paragraph(f"Faturamento Base<br/><font size=6 color='#CBD5E1'>Ref: {periodo_ref}</font>", estilos['tabela_th']),
                Paragraph("Custo Tributário Anual<br/><font size=6 color='#CBD5E1'>(Composição do Recolhimento)</font>", estilos['tabela_th']),
                Paragraph("Alíquota Efetiva Global", estilos['tabela_th']),
                Paragraph("Variação Anual vs Vigente", estilos['tabela_th'])
            ],
            [
                Paragraph("<b>Situação Atual (Vigente)</b><br/><font size=6 color='#64748B'>Guia Única DAS (Balancete/PGDAS)</font>", estilos['tabela_td']),
                Paragraph(format_br(fat_anual), estilos['tabela_td_dir']),
                Paragraph(f"<b>{format_br(das_global)}</b><br/><font size=6 color='#64748B'>Consumo: {format_br(consumo_vigente)} | Renda/CPP: {format_br(renda_cpp_vigente)}</font>", estilos['tabela_td_dir']),
                Paragraph(f"<b>{aliq_global:.2f}%</b>", estilos['tabela_td_dir']),
                Paragraph("Marco Zero", estilos['tabela_td'])
            ],
            [
                Paragraph("<b>Cenário A: Simples Tradicional</b><br/><font size=6 color='#059669'>Regime Unificado Preservado (Art. 146 CF)</font>", estilos['tabela_td']),
                Paragraph(format_br(fat_anual), estilos['tabela_td_dir']),
                Paragraph(f"<b>{format_br(das_global)}</b><br/><font size=6 color='#059669'>Recolhimento 100% no DAS Unificado</font>", estilos['tabela_td_dir']),
                Paragraph(f"<b>{aliq_global:.2f}%</b>", estilos['tabela_td_dir']),
                Paragraph("<font color='#059669'><b>R$ 0,00 (0,0%) [Estável]</b></font>", estilos['tabela_td_dir'])
            ],
            [
                Paragraph("<b>Cenário B: Simples Misto / Híbrido</b><br/><font size=6 color='#64748B'>IBS/CBS por fora + DAS Renda/CPP</font>", estilos['tabela_td']),
                Paragraph(format_br(fat_anual), estilos['tabela_td_dir']),
                Paragraph(f"<b>{format_br(custo_misto_total)}</b><br/><font size=6 color='#64748B'>IBS/CBS: {format_br(tributo_futuro)} + DAS: {format_br(renda_cpp_vigente)}</font>", estilos['tabela_td_dir']),
                Paragraph(f"<b>{aliq_misto_total:.2f}%</b>", estilos['tabela_td_dir']),
                Paragraph(f"<b><font color='{cor_delta_misto.hexval()}'>{sinal_misto}{format_br(delta_misto_nominal)} ({sinal_misto}{delta_misto_perc:.1f}%)</font></b>", estilos['tabela_td_dir'])
            ]
        ]
        t_comp = Table(dados_comparativo, colWidths=[48 * mm, 30 * mm, 40 * mm, 30 * mm, 34 * mm])
        t_comp.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), COR_PRIMARIA),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.5, COR_BORDA),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, COR_SUAVE]),
            ('TOPPADDING', (0, 0), (-1, -1), 2.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5)
        ]))
        elements.append(t_comp)
        elements.append(Spacer(1, 1 * mm))
        nota_escopo = (
            f"<font size=6.2 color='#64748B'>* <b>Auditoria Contábil ({periodo_ref}):</b> O balancete analítico apura recolhimento anual real de <b>{format_br(das_global)}</b> ({aliq_global:.2f}% da receita), "
            f"composto tecnicamente por tributos sobre o consumo (PIS, COFINS e ISS substituídos na reforma por IBS/CBS) e tributos sobre renda e previdência (IRPJ, CSLL e CPP patronal). "
            f"A EC 132/2023 garante a opção de manter o Simples Tradicional sem aumento compulsório em 2033.</font>"
        )
        elements.append(Paragraph(nota_escopo, estilos['texto']))
        elements.append(Spacer(1, 2.5 * mm))
    else:
        dados_comparativo = [
            [
                Paragraph("Cenário", estilos['tabela_th']),
                Paragraph(f"Faturamento Base<br/><font size=6 color='#CBD5E1'>Ref: {periodo_ref}</font>", estilos['tabela_th']),
                Paragraph("Tributação Anual<br/><font size=6 color='#CBD5E1'>(Consumo/Receita)*</font>", estilos['tabela_th']),
                Paragraph("Alíquota Efetiva Líquida", estilos['tabela_th']),
                Paragraph("Variação Anual", estilos['tabela_th'])
            ],
            [
                Paragraph("<b>Situação Atual (Vigente)</b>", estilos['tabela_td']),
                Paragraph(format_br(resumo.get("faturamento_anual", 0.0)), estilos['tabela_td_dir']),
                Paragraph(format_br(tributo_atual), estilos['tabela_td_dir']),
                Paragraph(f"{resumo.get('carga_atual_percentual', 0.0):.2f}%", estilos['tabela_td_dir']),
                Paragraph("Marco Zero", estilos['tabela_td'])
            ],
            [
                Paragraph("<b>Novo Sistema (2033 - Pleno)</b>", estilos['tabela_td']),
                Paragraph(format_br(resumo.get("faturamento_anual", 0.0)), estilos['tabela_td_dir']),
                Paragraph(format_br(tributo_futuro), estilos['tabela_td_dir']),
                Paragraph(f"{resumo.get('carga_futura_percentual', 0.0):.2f}%", estilos['tabela_td_dir']),
                Paragraph(f"<b><font color='{cor_delta.hexval()}'>{sinal_delta}{format_br(delta_nominal)} ({sinal_delta}{delta_perc:.2f}%)</font></b>", estilos['tabela_td_dir'])
            ]
        ]
        t_comp = Table(dados_comparativo, colWidths=[45 * mm, 32 * mm, 35 * mm, 35 * mm, 35 * mm])
        t_comp.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), COR_PRIMARIA),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.5, COR_BORDA),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, COR_SUAVE]),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3)
        ]))
        elements.append(t_comp)
        elements.append(Spacer(1, 1 * mm))
        nota_escopo = f"<font size=6.5 color='#64748B'>* <b>Período Contábil Auditado:</b> {periodo_ref} (12 meses acumulados). <b>Nota de Escopo Legal:</b> Avaliação exclusiva dos tributos sobre o consumo (PIS, COFINS, ISS e ICMS substituídos por IBS e CBS). IRPJ e CSLL sobre o lucro contábil continuam regidos pelas normas vigentes.</font>"
        elements.append(Paragraph(nota_escopo, estilos['texto']))
        elements.append(Spacer(1, 3 * mm))

    return elements, delta_nominal


def build_sensibilidade_creditos(
    resultado_apuracao: Dict[str, Any],
    delta_nominal: float,
    estilos: Dict[str, Any]
) -> List:
    """Monta a seção de análise de créditos operacionais, folha de pagamento e break-even."""
    elements = []
    elements.append(Paragraph("2. ANÁLISE DE CRÉDITOS OPERACIONAIS & FOLHA DE PAGAMENTO", estilos['secao']))
    indicadores = resultado_apuracao.get("indicadores_credito", {})
    termometro = indicadores.get("termometro_folha", {})
    breakeven = indicadores.get("ponto_equilibrio", {})
    auditoria_forn = indicadores.get("auditoria_fornecedores", {})

    diagnostico_credito = termometro.get("diagnostico", "Análise de sensibilidade concluída.")

    custo_total_op = termometro.get("custo_total_operacional", 0.0) or 1.0
    outras_desp_val = termometro.get("outras_despesas_valor", 0.0)

    # Se outras_despesas_valor não estiver no termômetro, verifica no resultado consolidado ou snapshot de entrada
    if outras_desp_val <= 0:
        tot_bal = (
            resultado_apuracao.get("total_despesas_balancete", 0.0)
            or resultado_apuracao.get("outras_despesas_operacionais", 0.0)
            or resultado_apuracao.get("dados_entrada_snapshot", {}).get("total_despesas_balancete", 0.0)
            or resultado_apuracao.get("dados_entrada_snapshot", {}).get("outras_despesas_operacionais", 0.0)
        )
        if tot_bal > custo_total_op:
            outras_desp_val = round(tot_bal - custo_total_op, 2)
            custo_total_op = round(tot_bal, 2)
        elif tot_bal > 0 and resultado_apuracao.get("outras_despesas_operacionais", 0.0) > 0:
            outras_desp_val = round(resultado_apuracao.get("outras_despesas_operacionais", 0.0), 2)
            custo_total_op = round(custo_total_op + outras_desp_val, 2)

    pct_outras = (outras_desp_val / custo_total_op * 100) if custo_total_op > 0 else 0.0
    insumos_norm = termometro.get("insumos_normal_valor", 0.0)
    sem_cred_pleno_pct = ((custo_total_op - insumos_norm) / custo_total_op * 100) if custo_total_op > 0 else 0.0
    aliquota_padrao = float(resultado_apuracao.get("detalhamento_futuro", {}).get("aliquota_padrao") or 28.20)

    dados_mix_custos = [
        [
            Paragraph("Componente Operacional", estilos['tabela_th']),
            Paragraph("Classificação de Crédito IBS/CBS", estilos['tabela_th']),
            Paragraph("Valor Anual (R$)", estilos['tabela_th']),
            Paragraph("% s/ Custo Total", estilos['tabela_th'])
        ],
        [
            Paragraph("Insumos/Serviços - Regime Normal", estilos['tabela_td']),
            Paragraph(f"<font color='#059669'><b>Crédito Pleno ({f'{aliquota_padrao:.2f}'.replace('.', ',')}%)</b></font>", estilos['tabela_td']),
            Paragraph(format_br(insumos_norm), estilos['tabela_td_dir']),
            Paragraph(f"{(insumos_norm / custo_total_op * 100):.2f}%", estilos['tabela_td_dir'])
        ],
        [
            Paragraph("Aquisições de Fornecedores Simples Nacional", estilos['tabela_td']),
            Paragraph(f"<font color='#D97706'>Crédito Restrito (DAS {auditoria_forn.get('aliquota_media_credito_simples', 4.50):.1f}%)</font>", estilos['tabela_td']),
            Paragraph(format_br(termometro.get("insumos_simples_valor", 0.0)), estilos['tabela_td_dir']),
            Paragraph(f"{(termometro.get('insumos_simples_valor', 0.0) / custo_total_op * 100):.2f}%", estilos['tabela_td_dir'])
        ],
        [
            Paragraph("Serviços Terceirizados MEI / Sem Crédito", estilos['tabela_td']),
            Paragraph("<font color='#DC2626'>Sem Direito a Crédito (0%)</font>", estilos['tabela_td']),
            Paragraph(format_br(termometro.get("insumos_mei_valor", 0.0)), estilos['tabela_td_dir']),
            Paragraph(f"{(termometro.get('insumos_mei_valor', 0.0) / custo_total_op * 100):.2f}%", estilos['tabela_td_dir'])
        ],
        [
            Paragraph("Folha de Pessoal CLT e Pró-labore", estilos['tabela_td']),
            Paragraph("<font color='#DC2626'>Vedação Legal (EC 132/23 - 0%)</font>", estilos['tabela_td']),
            Paragraph(format_br(termometro.get("folha_valor", 0.0)), estilos['tabela_td_dir']),
            Paragraph(f"{(termometro.get('folha_valor', 0.0) / custo_total_op * 100):.2f}%", estilos['tabela_td_dir'])
        ],
        [
            Paragraph("Outros Custos/Despesas Operacionais", estilos['tabela_td']),
            Paragraph("<font color='#DC2626'>Sem Direito a Crédito (0%)</font>", estilos['tabela_td']),
            Paragraph(format_br(outras_desp_val), estilos['tabela_td_dir']),
            Paragraph(f"{pct_outras:.2f}%", estilos['tabela_td_dir'])
        ],
        [
            Paragraph("<b>Total de Custos Operacionais Apurados</b>", estilos['tabela_td']),
            Paragraph(f"<b>Sem Crédito Pleno: {sem_cred_pleno_pct:.2f}%</b>", estilos['tabela_td']),
            Paragraph(f"<b>{format_br(custo_total_op)}</b>", estilos['tabela_td_dir']),
            Paragraph("<b>100,00%</b>", estilos['tabela_td_dir'])
        ]
    ]
    t_mix = Table(dados_mix_custos, colWidths=[65 * mm, 50 * mm, 35 * mm, 32 * mm])
    t_mix.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), COR_DESTAQUE),
        ('GRID', (0, 0), (-1, -1), 0.5, COR_BORDA),
        ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, COR_SUAVE]),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor("#EEF2F6")),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5)
    ]))
    elements.append(t_mix)
    elements.append(Spacer(1, 3 * mm))

    status_be = breakeven.get("status_equilibrio")
    if not status_be:
        status_be = "SUPERAVIT" if breakeven.get("delta_imposto", 0.0) <= 0 else "DEFICIT"

    compras_nec = breakeven.get("compras_necessarias_break_even", 0.0)
    pct_nec = breakeven.get("percentual_compras_sobre_receita", 0.0)
    cred_nec = breakeven.get("creditos_necessarios_break_even", 0.0)

    compras_reais = breakeven.get("compras_reais_apuradas", 0.0)
    if not compras_reais or compras_reais <= 0:
        compras_reais = (termometro.get("custo_total_operacional", 0.0) - termometro.get("folha_valor", 0.0))

    cred_reais = breakeven.get("creditos_reais_apurados", 0.0)
    if not cred_reais or cred_reais <= 0:
        cred_reais = auditoria_forn.get("credito_real_apurado", 0.0)

    razao_cob = breakeven.get("razao_cobertura_pct")
    if razao_cob is None:
        razao_cob = (cred_reais / cred_nec * 100.0) if cred_nec > 0 else 100.0

    margem_seg = breakeven.get("margem_seguranca_pct")
    if margem_seg is None:
        margem_seg = razao_cob - 100.0

    if status_be == "SUPERAVIT":
        bloco_be = (
            f"<b>Ponto de Equilíbrio Fiscal (Break-Even):</b> Para não haver aumento de impostos em relação ao atual, o piso anual de compras com crédito seria de <b>{format_br(compras_nec)}</b> ({pct_nec:.2f}% da receita bruta), gerando {format_br(cred_nec)} em créditos tributários.<br/>"
            f"<b>Posição Real da Empresa:</b> <font color='#059669'><b>Zona de Conforto (Superávit de Créditos)</b></font>. A entidade apura <b>{format_br(compras_reais)}</b> em insumos e serviços ({format_br(cred_reais)} em créditos), cobrindo <b>{razao_cob:.1f}%</b> do piso de equilíbrio (+{margem_seg:.1f}% de margem de segurança). Esse excedente de créditos sustenta a expressiva economia tributária obtida."
        )
    else:
        reajuste_nec = breakeven.get("reajuste_preco_necessario_pct", 0.0)
        bloco_be = (
            f"<b>Ponto de Equilíbrio Fiscal (Break-Even):</b> Para neutralizar a variação de carga tributária, o piso anual de compras com crédito seria de <b>{format_br(compras_nec)}</b> ({pct_nec:.2f}% da receita bruta), gerando {format_br(cred_nec)} em créditos tributários.<br/>"
            f"<b>Posição Real da Empresa:</b> <font color='#DC2626'><b>Abaixo do Ponto de Equilíbrio (Déficit de Créditos)</b></font>. As compras com crédito ({format_br(compras_reais)}) cobrem <b>{razao_cob:.1f}%</b> do piso necessário. Recomenda-se priorizar compras no Regime Normal ou aplicar reajuste de preços de <b>{reajuste_nec:.2f}%</b> para preservar a margem líquida."
        )

    risco_bruto = termometro.get('classificacao_risco', 'NEUTRO')
    if delta_nominal < 0 and risco_bruto in ["MEDIO_RISCO", "ALTO_RISCO"]:
        rotulo_risco = "RISCO OPERACIONAL MITIGADO (BLINDAGEM SETORIAL)"
        cor_risco_hex = "#059669"
        sub_diagnostico = f"Embora {termometro.get('proporcao_sem_credito_pct', 0.0):.2f}% dos custos não gerem crédito pleno (folha CLT e prestadores), a alíquota reduzida de saída combinada aos créditos plenos de {f'{aliquota_padrao:.2f}'.replace('.', ',')}% sobre os insumos elimina qualquer risco de compressão de margem."
    else:
        rotulo_risco = risco_bruto
        cor_risco_map = {"ALTO_RISCO": "#DC2626", "MEDIO_RISCO": "#D97706", "BAIXO_RISCO": "#059669"}
        cor_risco_hex = cor_risco_map.get(risco_bruto, "#475569")
        sub_diagnostico = diagnostico_credito

    texto_credito = f"""
    <b>Classificação de Sensibilidade Operacional:</b> <font color='{cor_risco_hex}'><b>{rotulo_risco}</b></font>.<br/>
    {sub_diagnostico}<br/>
    {bloco_be}
    """
    elements.append(Paragraph(texto_credito, estilos['texto']))
    elements.append(Spacer(1, 3.5 * mm))

    return elements


def build_secao_b2b_simples(
    resultado_apuracao: Dict[str, Any],
    num_secao: int,
    estilos: Dict[str, Any]
) -> Tuple[List, int]:
    """Monta a seção opcional de análise B2B e arbitragem do Simples Nacional se aplicável."""
    decisao_simples = resultado_apuracao.get("decisao_simples")
    if not decisao_simples:
        return [], num_secao

    elements = []
    bloco_secao_simples = []
    bloco_secao_simples.append(Paragraph(f"{num_secao}. ANÁLISE DE IMPACTO COMERCIAL B2B & ARBITRAGEM DO SIMPLES NACIONAL", estilos['secao']))
    novo_num_secao = num_secao + 1

    cen_trad = decisao_simples.get("cenario_tradicional", {})
    cen_misto = decisao_simples.get("cenario_misto", {})

    texto_b2b_explicacao = """
    <b>Demanda por Créditos da Carteira B2B:</b> Na sistemática da Reforma Tributária (EC 132/2023), clientes pessoas jurídicas tributados pelo Regime Normal (Lucro Real ou Lucro Presumido) demandam créditos plenos de IBS/CBS para abater de suas operações. 
    Ao contratar empresas no <b>Simples Nacional Puro/Tradicional</b>, o tomador aproveita apenas o crédito restrito da guia DAS (apenas ~3% a 5%), arcando com uma perda de créditos superior a 20 pontos percentuais. 
    <b>Quanto maior a participação de clientes B2B na carteira da empresa, mais intensa e consistente será a cobrança comercial</b> por concessão de descontos compensatórios ou ameaça de substituição por fornecedores que transfiram créditos integrais.
    """
    bloco_secao_simples.append(Paragraph(texto_b2b_explicacao, estilos['texto']))
    bloco_secao_simples.append(Spacer(1, 2 * mm))

    origem_b2b = resultado_apuracao.get("origem_b2b") or "ESTIMADO_SEM_A10"
    pct_b2b_val = float(decisao_simples.get("percentual_b2b", 50.0) or 50.0)
    pct_b2c_val = round(100.0 - pct_b2b_val, 2)

    if origem_b2b == "DOMINIO_SERVICOS_AUDITADO":
        bloco_auditoria_a10 = f"""
        <font color='#059669'><b>✓ CERTIFICAÇÃO DE AUDITORIA DE CLIENTES (DOMÍNIO SISTEMAS - SERVIÇOS PRESTADOS):</b></font><br/>
        O percentual de adquirentes corporativos (<b>{pct_b2b_val:.1f}% B2B</b> vs <b>{pct_b2c_val:.1f}% B2C</b>) foi <b>apurado e certificado com exatidão matemática</b> com base no relatório analítico de Serviços Prestados do sistema <b>Domínio</b> anexado ao dossiê, discriminando nota por nota os tomadores pessoa jurídica (CNPJ) e pessoa física (CPF). A base de clientes aptos a créditos de IBS/CBS está 100% auditada documentalmente.
        """
        bg_box = colors.HexColor("#ECFDF5")
        border_box = colors.HexColor("#059669")
    elif origem_b2b == "A10_AUDITADO":
        bloco_auditoria_a10 = f"""
        <font color='#059669'><b>✓ CERTIFICAÇÃO DE AUDITORIA DE CLIENTES (SISTEMA A10):</b></font><br/>
        O percentual de adquirentes corporativos (<b>{pct_b2b_val:.1f}% B2B</b> vs <b>{pct_b2c_val:.1f}% B2C</b>) foi <b>apurado e certificado com exatidão</b> com base no relatório analítico de faturamento do sistema <b>A10</b> anexado ao dossiê. A base de clientes interessados em créditos de IBS/CBS está 100% auditada documentalmente.
        """
        bg_box = colors.HexColor("#ECFDF5")
        border_box = colors.HexColor("#059669")
    else:
        bloco_auditoria_a10 = f"""
        <font color='#D97706'><b>⚠ RESSALVA DE AUDITORIA: RELATÓRIO ANALÍTICO DE CLIENTES NÃO ANEXADO:</b></font><br/>
        O percentual de clientes corporativos (B2B: <b>{pct_b2b_val:.1f}%</b>) adotado neste parecer baseia-se em <b>estimativa preliminar declarada</b>, pois não foi anexado relatório analítico de destinatários (Sistema A10 ou Domínio Serviços Prestados com CNPJ vs CPF).<br/>
        <b>Nota Técnica aos Sócios:</b> Somente com o relatório analítico de notas fiscais é possível comprovar com certeza matemática o percentual real de clientes interessados em créditos na Reforma Tributária. Recomenda-se o upload do relatório de Serviços do Domínio ou Vendas do A10 para cálculo exato e definitivo antes de qualquer opção formal por Simples Misto ou migração de regime.
        """
        bg_box = colors.HexColor("#FFFBEB")
        border_box = colors.HexColor("#D97706")

    t_box_a10 = Table([[Paragraph(bloco_auditoria_a10, estilos['texto'])]], colWidths=[182 * mm])
    t_box_a10.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), bg_box),
        ('BOX', (0, 0), (-1, -1), 0.75, border_box),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6)
    ]))
    bloco_secao_simples.append(t_box_a10)
    bloco_secao_simples.append(Spacer(1, 3 * mm))

    aliq_cred_misto = decisao_simples.get("aliquota_credito_transferido_misto") or resultado_apuracao.get("detalhamento_futuro", {}).get("aliquota_efetiva", 26.50)
    aliq_cred_texto = f"{aliq_cred_misto:.2f}%".replace(".00%", "%")

    dados_simples = [
        [
            Paragraph("Modelo de Enquadramento", estilos['tabela_th']),
            Paragraph("Crédito Transferido ao Cliente", estilos['tabela_th']),
            Paragraph("Custo Tributário Direto", estilos['tabela_th']),
            Paragraph("Risco Comercial B2B", estilos['tabela_th']),
            Paragraph("Custo Efetivo Ponderado", estilos['tabela_th'])
        ],
        [
            Paragraph("<b>Simples Tradicional</b><br/><font size=6.5 color='#64748B'>Tudo unificado no DAS</font>", estilos['tabela_td']),
            Paragraph("<font color='#DC2626'>Restrito (~3% a 5%)</font>", estilos['tabela_td']),
            Paragraph(format_br(cen_trad.get("custo_tributario_direto") or cen_trad.get("custo_tributario_total", 0.0)), estilos['tabela_td_dir']),
            Paragraph(format_br(cen_trad.get("risco_comercial_b2b", 0.0)), estilos['tabela_td_dir']),
            Paragraph(f"<b>{format_br(cen_trad.get('custo_efetivo_ponderado', 0.0))}</b>", estilos['tabela_td_dir'])
        ],
        [
            Paragraph("<b>Simples Misto / Híbrido</b><br/><font size=6.5 color='#64748B'>IBS/CBS por fora (Art. 146 CF)</font>", estilos['tabela_td']),
            Paragraph(f"<font color='#059669'><b>Integral da Op. ({aliq_cred_texto})</b></font>", estilos['tabela_td']),
            Paragraph(format_br(cen_misto.get("custo_tributario_direto") or cen_misto.get("custo_total_misto", 0.0)), estilos['tabela_td_dir']),
            Paragraph("R$ 0,00 (Protegido)", estilos['tabela_td_dir']),
            Paragraph(f"<b>{format_br(cen_misto.get('custo_efetivo_ponderado', cen_misto.get('custo_total_misto', 0.0)))}</b>", estilos['tabela_td_dir'])
        ]
    ]
    t_simples = Table(dados_simples, colWidths=[52 * mm, 38 * mm, 32 * mm, 30 * mm, 30 * mm])
    t_simples.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), COR_PRIMARIA),
        ('GRID', (0, 0), (-1, -1), 0.5, COR_BORDA),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, COR_SUAVE]),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3)
    ]))
    bloco_secao_simples.append(t_simples)
    bloco_secao_simples.append(Spacer(1, 2.5 * mm))

    rec_cor = "#059669" if decisao_simples.get("opcao_recomendada") == "MISTO" else "#1E293B"
    texto_veredito = f"<b>Recomendação Estratégica:</b> <font color='{rec_cor}'><b>{decisao_simples.get('resumo_executivo', '')}</b></font>"
    bloco_secao_simples.append(Paragraph(texto_veredito, estilos['texto']))
    bloco_secao_simples.append(Spacer(1, 4 * mm))

    elements.append(KeepTogether(bloco_secao_simples))
    return elements, novo_num_secao
