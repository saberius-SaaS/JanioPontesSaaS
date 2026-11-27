"""
Seção de Detalhamento e Memória de Cálculo por Regime Tributário.
Abertura analítica para Simples Nacional, Lucro Presumido e Lucro Real.
"""
from typing import Dict, Any, List
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import Table, TableStyle, Paragraph, Spacer

from .styles import COR_SUAVE, COR_BORDA, format_br, format_pct
from .sections_quadro import _cor_regime, _badge_recomendado
from ..types import CenarioTributarioResult, RelatorioComparativoResult


def build_detalhamento_cenarios(
    relatorio: RelatorioComparativoResult,
    estilos: Dict[str, Any]
) -> List:
    """Seção 2: Detalhamento da composição tributária de cada regime elegível."""
    elements = []
    elements.append(Paragraph("2. MEMÓRIA DE CÁLCULO — DETALHAMENTO POR REGIME", estilos['secao']))
    elements.append(Paragraph(
        "<font size=7 color='#64748B'>Abertura analítica de cada componente tributário, "
        "com bases legais e premissas de cálculo aplicadas.</font>",
        estilos['texto']
    ))
    elements.append(Spacer(1, 3 * mm))

    regimes_ordem = ["SIMPLES_NACIONAL", "LUCRO_PRESUMIDO", "LUCRO_REAL"]
    secao_letra = ["A", "B", "C"]
    nomes_display = {
        "SIMPLES_NACIONAL": "Simples Nacional",
        "LUCRO_PRESUMIDO": "Lucro Presumido",
        "LUCRO_REAL": "Lucro Real"
    }

    for idx, regime_key in enumerate(regimes_ordem):
        cenario = relatorio.cenarios.get(regime_key)
        if not cenario:
            continue

        badge = _badge_recomendado(cenario.regime, relatorio.regime_recomendado)
        elements.append(Paragraph(
            f"2.{secao_letra[idx]}. {nomes_display.get(regime_key, cenario.regime)}{badge}",
            estilos['subsecao']
        ))

        if not cenario.elegivel:
            elements.append(Paragraph(
                f"<font color='#991B1B'><b>Inelegível:</b> {cenario.motivo_inelegibilidade}</font>",
                estilos['texto']
            ))
            elements.append(Spacer(1, 3 * mm))
            continue

        det = cenario.detalhes or {}
        linhas_det = []

        if regime_key == "SIMPLES_NACIONAL":
            linhas_det = _build_linhas_simples(cenario, det, estilos)
        elif regime_key == "LUCRO_PRESUMIDO":
            linhas_det = _build_linhas_presumido(cenario, det, estilos)
        elif regime_key == "LUCRO_REAL":
            linhas_det = _build_linhas_real(cenario, det, estilos)

        if linhas_det:
            header_det = [
                Paragraph("<b>Item</b>", estilos['tabela_th']),
                Paragraph("<b>Descrição / Base Legal</b>", estilos['tabela_th']),
                Paragraph("<b>Base de Cálculo</b>", estilos['tabela_th']),
                Paragraph("<b>Alíquota</b>", estilos['tabela_th']),
                Paragraph("<b>Valor Apurado</b>", estilos['tabela_th']),
            ]
            all_rows = [header_det] + linhas_det

            # Linha de total
            all_rows.append([
                Paragraph("", estilos['tabela_td']),
                Paragraph("<b>TOTAL TRIBUTAÇÃO ANUAL</b>", estilos['tabela_td']),
                Paragraph("", estilos['tabela_td']),
                Paragraph(f"<b>{format_pct(cenario.aliquota_efetiva * 100)}</b>", estilos['tabela_td_dir']),
                Paragraph(f"<b>{format_br(cenario.total_tributos)}</b>", estilos['tabela_td_dir']),
            ])

            t_det = Table(all_rows, colWidths=[8 * mm, 65 * mm, 35 * mm, 22 * mm, 32 * mm], repeatRows=1)
            cor_reg = _cor_regime(cenario.regime)
            t_det.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), cor_reg),
                ('GRID', (0, 0), (-1, -1), 0.4, COR_BORDA),
                ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, COR_SUAVE]),
                ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor("#EEF2FF")),
                ('TOPPADDING', (0, 0), (-1, -1), 2),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
            ]))
            elements.append(t_det)

        elements.append(Spacer(1, 4 * mm))

    return elements


def _build_linhas_simples(
    cenario: CenarioTributarioResult,
    det: Dict[str, Any],
    estilos: Dict[str, Any]
) -> List:
    """Monta linhas detalhadas do Simples Nacional."""
    anexo = det.get("anexo_enquadrado", "ANEXO_III")
    fator_r = det.get("fator_r_apurado", 0.0)
    aliq_das = det.get("aliquota_efetiva_das", 0.0)
    cpp_destacado = det.get("cpp_destacado", False)
    regra_reforma = det.get("regra_reforma", "")

    linhas = [
        [
            Paragraph("1", estilos['tabela_td_centro']),
            Paragraph(
                f"<b>DAS – Guia Única ({anexo.replace('_', ' ')})</b><br/>"
                f"<font size=5.5 color='#64748B'>LC 123/2006 | Fator R: {format_pct(fator_r * 100)}</font>",
                estilos['tabela_td']
            ),
            Paragraph(format_br(cenario.faturamento_base), estilos['tabela_td_dir']),
            Paragraph(format_pct(aliq_das * 100), estilos['tabela_td_dir']),
            Paragraph(format_br(cenario.tributos_sobre_faturamento), estilos['tabela_td_dir']),
        ]
    ]

    if cpp_destacado:
        linhas.append([
            Paragraph("2", estilos['tabela_td_centro']),
            Paragraph(
                "<b>CPP Patronal Destacado</b><br/>"
                "<font size=5.5 color='#64748B'>Anexo IV – CPP 28,8% sobre folha (Art. 18 §5º-C LC 123)</font>",
                estilos['tabela_td']
            ),
            Paragraph(format_br(cenario.faturamento_base), estilos['tabela_td_dir']),
            Paragraph("28,80%", estilos['tabela_td_dir']),
            Paragraph(format_br(cenario.inss_patronal_folha), estilos['tabela_td_dir']),
        ])

    if regra_reforma:
        linhas.append([
            Paragraph("", estilos['tabela_td_centro']),
            Paragraph(
                f"<font size=5.5 color='#0369A1'><i>{regra_reforma}</i></font>",
                estilos['tabela_td']
            ),
            Paragraph("", estilos['tabela_td']),
            Paragraph("", estilos['tabela_td']),
            Paragraph("", estilos['tabela_td']),
        ])

    return linhas


def _build_linhas_presumido(
    cenario: CenarioTributarioResult,
    det: Dict[str, Any],
    estilos: Dict[str, Any]
) -> List:
    """Monta linhas detalhadas do Lucro Presumido."""
    fed_nome = det.get("tributo_federal_nome", "PIS/COFINS")
    fed_valor = det.get("tributo_federal_consumo", 0.0)
    local_nome = det.get("tributo_local_nome", "ISS/ICMS")
    local_valor = det.get("tributo_local_valor", 0.0)
    presuncao_irpj = det.get("presuncao_irpj", 0.32)
    presuncao_csll = det.get("presuncao_csll", 0.32)
    adicional_irpj = det.get("adicional_irpj", 0.0)
    detalhe_consumo = det.get("detalhe_consumo", "")

    base_irpj = cenario.faturamento_base * presuncao_irpj
    base_csll = cenario.faturamento_base * presuncao_csll

    linhas = [
        # 1) Tributos sobre consumo federal
        [
            Paragraph("1", estilos['tabela_td_centro']),
            Paragraph(
                f"<b>{fed_nome}</b><br/>"
                f"<font size=5.5 color='#64748B'>{detalhe_consumo}</font>",
                estilos['tabela_td']
            ),
            Paragraph(format_br(cenario.faturamento_base), estilos['tabela_td_dir']),
            Paragraph(format_pct((fed_valor / cenario.faturamento_base * 100) if cenario.faturamento_base > 0 else 0), estilos['tabela_td_dir']),
            Paragraph(format_br(fed_valor), estilos['tabela_td_dir']),
        ],
        # 2) Tributo local
        [
            Paragraph("2", estilos['tabela_td_centro']),
            Paragraph(
                f"<b>{local_nome}</b><br/>"
                f"<font size=5.5 color='#64748B'>Tributo municipal/estadual sobre faturamento</font>",
                estilos['tabela_td']
            ),
            Paragraph(format_br(cenario.faturamento_base), estilos['tabela_td_dir']),
            Paragraph(format_pct((local_valor / cenario.faturamento_base * 100) if cenario.faturamento_base > 0 else 0), estilos['tabela_td_dir']),
            Paragraph(format_br(local_valor), estilos['tabela_td_dir']),
        ],
        # 3) IRPJ
        [
            Paragraph("3", estilos['tabela_td_centro']),
            Paragraph(
                f"<b>IRPJ – Lucro Presumido</b><br/>"
                f"<font size=5.5 color='#64748B'>Base: {format_pct(presuncao_irpj * 100)} × Receita = {format_br(base_irpj)} | "
                f"15% + adic. 10% s/ excedente R$ 240 mil</font>",
                estilos['tabela_td']
            ),
            Paragraph(format_br(base_irpj), estilos['tabela_td_dir']),
            Paragraph("15% (+10%)", estilos['tabela_td_dir']),
            Paragraph(format_br(cenario.irpj), estilos['tabela_td_dir']),
        ],
        # 4) CSLL
        [
            Paragraph("4", estilos['tabela_td_centro']),
            Paragraph(
                f"<b>CSLL – Lucro Presumido</b><br/>"
                f"<font size=5.5 color='#64748B'>Base: {format_pct(presuncao_csll * 100)} × Receita = {format_br(base_csll)} | 9%</font>",
                estilos['tabela_td']
            ),
            Paragraph(format_br(base_csll), estilos['tabela_td_dir']),
            Paragraph("9,00%", estilos['tabela_td_dir']),
            Paragraph(format_br(cenario.csll), estilos['tabela_td_dir']),
        ],
        # 5) INSS Patronal
        [
            Paragraph("5", estilos['tabela_td_centro']),
            Paragraph(
                "<b>INSS Patronal + RAT + Terceiros</b><br/>"
                "<font size=5.5 color='#64748B'>20% + 3% RAT + 5,8% Terceiros = 28,8% sobre folha bruta</font>",
                estilos['tabela_td']
            ),
            Paragraph("Folha Bruta", estilos['tabela_td_dir']),
            Paragraph("28,80%", estilos['tabela_td_dir']),
            Paragraph(format_br(cenario.inss_patronal_folha), estilos['tabela_td_dir']),
        ],
    ]

    if adicional_irpj > 0:
        linhas.append([
            Paragraph("", estilos['tabela_td_centro']),
            Paragraph(
                f"<font size=5.5 color='#92400E'><i>⚠ Adicional de IRPJ: {format_br(adicional_irpj)} "
                f"(10% sobre lucro presumido excedente a R$ 240 mil/ano)</i></font>",
                estilos['tabela_td']
            ),
            Paragraph("", estilos['tabela_td']),
            Paragraph("", estilos['tabela_td']),
            Paragraph("", estilos['tabela_td']),
        ])

    return linhas


def _build_linhas_real(
    cenario: CenarioTributarioResult,
    det: Dict[str, Any],
    estilos: Dict[str, Any]
) -> List:
    """Monta linhas detalhadas do Lucro Real."""
    fed_nome = det.get("tributo_federal_nome", "PIS/COFINS Líquido")
    consumo_liquido = det.get("tributo_federal_consumo", 0.0)
    creditos = det.get("creditos_aproveitados", 0.0)
    detalhe_consumo = det.get("detalhe_consumo", "")
    local_nome = det.get("tributo_local_nome", "ISS/ICMS")
    local_valor = det.get("tributo_local_valor", 0.0)
    lucro_apurado = det.get("lucro_apurado_antes_compensacao", 0.0)
    lucro_tributavel = det.get("lucro_tributavel_apurado", 0.0)
    prejuizo_inicial = det.get("prejuizo_acumulado_inicial", 0.0)
    trava_30 = det.get("limite_trava_30_pct", 0.0)
    prejuizo_compensado = det.get("prejuizo_compensado", 0.0)
    saldo_prejuizo = det.get("saldo_prejuizo_remanescente", 0.0)
    economia_prejuizo = det.get("economia_compensacao_prejuizo", 0.0)
    adicional_irpj = det.get("adicional_irpj", 0.0)

    linhas = [
        # 1) Tributos s/ consumo (líquido de créditos)
        [
            Paragraph("1", estilos['tabela_td_centro']),
            Paragraph(
                f"<b>{fed_nome}</b><br/>"
                f"<font size=5.5 color='#64748B'>{detalhe_consumo}</font><br/>"
                f"<font size=5.5 color='#059669'>Créditos aproveitados: {format_br(creditos)}</font>",
                estilos['tabela_td']
            ),
            Paragraph(f"{format_br(cenario.faturamento_base)}<br/>"
                       f"<font size=5.5 color='#64748B'>(Líq. créditos)</font>",
                       estilos['tabela_td_dir']),
            Paragraph("Líquido", estilos['tabela_td_dir']),
            Paragraph(format_br(consumo_liquido), estilos['tabela_td_dir']),
        ],
        # 2) Tributo local
        [
            Paragraph("2", estilos['tabela_td_centro']),
            Paragraph(
                f"<b>{local_nome}</b><br/>"
                f"<font size=5.5 color='#64748B'>Tributo municipal/estadual sobre faturamento</font>",
                estilos['tabela_td']
            ),
            Paragraph(format_br(cenario.faturamento_base), estilos['tabela_td_dir']),
            Paragraph(format_pct((local_valor / cenario.faturamento_base * 100) if cenario.faturamento_base > 0 else 0), estilos['tabela_td_dir']),
            Paragraph(format_br(local_valor), estilos['tabela_td_dir']),
        ],
        # 3) IRPJ
        [
            Paragraph("3", estilos['tabela_td_centro']),
            Paragraph(
                f"<b>IRPJ – Lucro Real</b><br/>"
                f"<font size=5.5 color='#64748B'>Lucro Apurado: {format_br(lucro_apurado)}"
                f"{f' − Compensação Prej. (30%): {format_br(prejuizo_compensado)}' if prejuizo_compensado > 0 else ''}<br/>"
                f"<b>Base Tributável: {format_br(lucro_tributavel)}</b> | 15% + adic. 10% s/ excedente R$ 240 mil</font>",
                estilos['tabela_td']
            ),
            Paragraph(format_br(lucro_tributavel), estilos['tabela_td_dir']),
            Paragraph("15% (+10%)", estilos['tabela_td_dir']),
            Paragraph(format_br(cenario.irpj), estilos['tabela_td_dir']),
        ],
        # 4) CSLL
        [
            Paragraph("4", estilos['tabela_td_centro']),
            Paragraph(
                f"<b>CSLL – Lucro Real</b><br/>"
                f"<font size=5.5 color='#64748B'>Lucro Apurado: {format_br(lucro_apurado)}"
                f"{f' − Compensação Prej. (30%): {format_br(prejuizo_compensado)}' if prejuizo_compensado > 0 else ''}<br/>"
                f"<b>Base Tributável: {format_br(lucro_tributavel)}</b> | 9%</font>",
                estilos['tabela_td']
            ),
            Paragraph(format_br(lucro_tributavel), estilos['tabela_td_dir']),
            Paragraph("9,00%", estilos['tabela_td_dir']),
            Paragraph(format_br(cenario.csll), estilos['tabela_td_dir']),
        ],
        # 5) INSS Patronal
        [
            Paragraph("5", estilos['tabela_td_centro']),
            Paragraph(
                "<b>INSS Patronal + RAT + Terceiros</b><br/>"
                "<font size=5.5 color='#64748B'>28,8% sobre folha bruta</font>",
                estilos['tabela_td']
            ),
            Paragraph("Folha Bruta", estilos['tabela_td_dir']),
            Paragraph("28,80%", estilos['tabela_td_dir']),
            Paragraph(format_br(cenario.inss_patronal_folha), estilos['tabela_td_dir']),
        ],
    ]

    # Notas sobre prejuízo fiscal
    if prejuizo_inicial > 0:
        linhas.append([
            Paragraph("", estilos['tabela_td_centro']),
            Paragraph(
                f"<font size=5.5 color='#0369A1'><b>Compensação de Prejuízos Fiscais / Base Negativa (Trava dos 30% - Lei 8.981/95)</b><br/>"
                f"Saldo anterior disponível: {format_br(prejuizo_inicial)} | "
                f"Limite de compensação (30% s/ Lucro de {format_br(lucro_apurado)}): {format_br(trava_30)}<br/>"
                f"<b>Valor abatido da base de IRPJ/CSLL: {format_br(prejuizo_compensado)}</b> | "
                f"Saldo remanescente para exercícios futuros: {format_br(saldo_prejuizo)}<br/>"
                f"Economia tributária efetiva gerada pelo abatimento: <b>{format_br(economia_prejuizo)}</b></font>",
                estilos['tabela_td']
            ),
            Paragraph("", estilos['tabela_td']),
            Paragraph("", estilos['tabela_td']),
            Paragraph("", estilos['tabela_td']),
        ])

    if adicional_irpj > 0:
        linhas.append([
            Paragraph("", estilos['tabela_td_centro']),
            Paragraph(
                f"<font size=5.5 color='#92400E'><i>⚠ Adicional de IRPJ: {format_br(adicional_irpj)} "
                f"(10% sobre lucro tributável excedente a R$ 240 mil/ano)</i></font>",
                estilos['tabela_td']
            ),
            Paragraph("", estilos['tabela_td']),
            Paragraph("", estilos['tabela_td']),
            Paragraph("", estilos['tabela_td']),
        ])

    return linhas
