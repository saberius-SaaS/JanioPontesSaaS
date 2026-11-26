"""
Seção do Quadro Comparativo Geral de Carga Tributária (Lado a Lado).
Apresenta Simples Nacional, Lucro Presumido e Lucro Real em formato consolidado.
"""
from typing import Dict, Any, List, Optional
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import Table, TableStyle, Paragraph, Spacer

from .styles import (
    COR_PRIMARIA, COR_DESTAQUE, COR_SUAVE, COR_BORDA,
    format_br, format_pct
)
from ..types import RelatorioComparativoResult


def _cor_regime(regime: str) -> colors.Color:
    """Retorna cor temática do regime para uso em tabelas."""
    r = regime.upper()
    if "SIMPLES" in r:
        return colors.HexColor("#0369A1")  # Sky
    if "PRESUMIDO" in r:
        return COR_DESTAQUE  # Indigo
    return colors.HexColor("#0F766E")  # Teal


def _badge_recomendado(regime: str, regime_recomendado: str) -> str:
    """Retorna sufixo visual se o regime for o recomendado."""
    if regime.upper() == regime_recomendado.upper():
        return " <font color='#059669'><b>★ RECOMENDADO</b></font>"
    return ""


def build_quadro_comparativo_geral(
    relatorio: RelatorioComparativoResult,
    estilos: Dict[str, Any]
) -> List:
    """Seção 1: Tabela comparativa lado a lado dos 3 regimes."""
    elements = []
    elements.append(Paragraph("1. QUADRO COMPARATIVO DE CARGA TRIBUTÁRIA", estilos['secao']))
    elements.append(Paragraph(
        f"<font size=7 color='#64748B'>Apuração para o exercício fiscal de <b>{relatorio.ano_vigencia}</b> "
        f"| Base: Receita Bruta Anual informada</font>",
        estilos['texto']
    ))
    elements.append(Spacer(1, 2 * mm))

    # Header da tabela
    header = [
        Paragraph("Componente Tributário", estilos['tabela_th']),
    ]
    regimes_ordem = ["SIMPLES_NACIONAL", "LUCRO_PRESUMIDO", "LUCRO_REAL"]
    nomes_display = {
        "SIMPLES_NACIONAL": "Simples Nacional",
        "LUCRO_PRESUMIDO": "Lucro Presumido",
        "LUCRO_REAL": "Lucro Real"
    }
    for regime_key in regimes_ordem:
        cenario = relatorio.cenarios.get(regime_key)
        if cenario:
            badge = _badge_recomendado(cenario.regime, relatorio.regime_recomendado)
            header.append(Paragraph(
                f"<b>{nomes_display.get(regime_key, cenario.regime)}</b>{badge}",
                estilos['tabela_th']
            ))

    # Linhas de dados
    rows = [header]

    # Elegibilidade
    row_eleg = [Paragraph("<b>Elegibilidade</b>", estilos['tabela_td'])]
    for regime_key in regimes_ordem:
        c = relatorio.cenarios.get(regime_key)
        if c:
            if c.elegivel:
                row_eleg.append(Paragraph(
                    "<font color='#059669'><b>✓ Elegível</b></font>", estilos['tabela_td_centro']
                ))
            else:
                motivo = c.motivo_inelegibilidade or "Não elegível"
                row_eleg.append(Paragraph(
                    f"<font color='#991B1B'><b>✗ Inelegível</b></font><br/>"
                    f"<font size=5.5 color='#64748B'>{motivo[:60]}</font>",
                    estilos['tabela_td_centro']
                ))
    rows.append(row_eleg)

    # Faturamento Base
    row_fat = [Paragraph("Faturamento Base (Receita Bruta)", estilos['tabela_td'])]
    for regime_key in regimes_ordem:
        c = relatorio.cenarios.get(regime_key)
        if c:
            row_fat.append(Paragraph(format_br(c.faturamento_base), estilos['tabela_td_dir']))
    rows.append(row_fat)

    # Tributos s/ Faturamento (PIS/COF, CBS, ISS, ICMS)
    row_fat_trib = [Paragraph(
        "Tributos s/ Faturamento<br/>"
        "<font size=5.5 color='#64748B'>(PIS/COF/CBS/ISS/ICMS)</font>",
        estilos['tabela_td']
    )]
    for regime_key in regimes_ordem:
        c = relatorio.cenarios.get(regime_key)
        if c:
            det = c.detalhes or {}
            descricao_extra = ""
            if regime_key == "SIMPLES_NACIONAL" and c.elegivel:
                anexo = det.get("anexo_enquadrado", "")
                descricao_extra = f"<br/><font size=5.5 color='#64748B'>DAS Global ({anexo})</font>"
            elif det.get("tributo_federal_nome"):
                fed = det.get("tributo_federal_nome", "")
                local = det.get("tributo_local_nome", "")
                descricao_extra = f"<br/><font size=5.5 color='#64748B'>{fed} + {local}</font>"
            row_fat_trib.append(Paragraph(
                f"{format_br(c.tributos_sobre_faturamento)}{descricao_extra}",
                estilos['tabela_td_dir']
            ))
    rows.append(row_fat_trib)

    # IRPJ
    row_irpj = [Paragraph("IRPJ<br/><font size=5.5 color='#64748B'>(Imposto de Renda PJ)</font>", estilos['tabela_td'])]
    for regime_key in regimes_ordem:
        c = relatorio.cenarios.get(regime_key)
        if c:
            det = c.detalhes or {}
            adicional = det.get("adicional_irpj", 0.0)
            extra = ""
            if adicional > 0 and regime_key != "SIMPLES_NACIONAL":
                extra = f"<br/><font size=5.5 color='#64748B'>(incl. adic. {format_br(adicional)})</font>"
            if regime_key == "SIMPLES_NACIONAL" and c.elegivel:
                row_irpj.append(Paragraph(
                    "<font size=6.5 color='#64748B'>Incluso no DAS</font>",
                    estilos['tabela_td_centro']
                ))
            else:
                row_irpj.append(Paragraph(
                    f"{format_br(c.irpj)}{extra}", estilos['tabela_td_dir']
                ))
    rows.append(row_irpj)

    # CSLL
    row_csll = [Paragraph("CSLL<br/><font size=5.5 color='#64748B'>(Contribuição Social)</font>", estilos['tabela_td'])]
    for regime_key in regimes_ordem:
        c = relatorio.cenarios.get(regime_key)
        if c:
            if regime_key == "SIMPLES_NACIONAL" and c.elegivel:
                row_csll.append(Paragraph(
                    "<font size=6.5 color='#64748B'>Incluso no DAS</font>",
                    estilos['tabela_td_centro']
                ))
            else:
                row_csll.append(Paragraph(format_br(c.csll), estilos['tabela_td_dir']))
    rows.append(row_csll)

    # INSS Patronal / CPP
    row_inss = [Paragraph(
        "INSS Patronal / CPP<br/>"
        "<font size=5.5 color='#64748B'>(Encargos s/ Folha)</font>",
        estilos['tabela_td']
    )]
    for regime_key in regimes_ordem:
        c = relatorio.cenarios.get(regime_key)
        if c:
            if regime_key == "SIMPLES_NACIONAL" and c.elegivel:
                det = c.detalhes or {}
                cpp_destacado = det.get("cpp_destacado", False)
                if cpp_destacado:
                    row_inss.append(Paragraph(
                        f"{format_br(c.inss_patronal_folha)}<br/>"
                        f"<font size=5.5 color='#991B1B'>CPP Destacado (Anexo IV)</font>",
                        estilos['tabela_td_dir']
                    ))
                else:
                    row_inss.append(Paragraph(
                        "<font size=6.5 color='#64748B'>Incluso no DAS</font>",
                        estilos['tabela_td_centro']
                    ))
            else:
                row_inss.append(Paragraph(format_br(c.inss_patronal_folha), estilos['tabela_td_dir']))
    rows.append(row_inss)

    # Linha separadora visual: TOTAL
    row_total = [Paragraph("<b>TOTAL TRIBUTOS ANUAIS</b>", estilos['tabela_td'])]
    for regime_key in regimes_ordem:
        c = relatorio.cenarios.get(regime_key)
        if c:
            if not c.elegivel:
                row_total.append(Paragraph(
                    "<font color='#991B1B'><b>N/A</b></font>",
                    estilos['tabela_td_centro']
                ))
            else:
                row_total.append(Paragraph(
                    f"<b>{format_br(c.total_tributos)}</b>", estilos['tabela_td_dir']
                ))
    rows.append(row_total)

    # Alíquota Efetiva
    row_aliq = [Paragraph("<b>Alíquota Efetiva Global</b>", estilos['tabela_td'])]
    for regime_key in regimes_ordem:
        c = relatorio.cenarios.get(regime_key)
        if c:
            if not c.elegivel:
                row_aliq.append(Paragraph("—", estilos['tabela_td_centro']))
            else:
                row_aliq.append(Paragraph(
                    f"<b>{format_pct(c.aliquota_efetiva * 100)}</b>", estilos['tabela_td_dir']
                ))
    rows.append(row_aliq)

    # Construir tabela
    n_cols = 1 + len([k for k in regimes_ordem if k in relatorio.cenarios])
    col_regime = (182 - 50) / max(n_cols - 1, 1)
    col_widths = [50 * mm] + [col_regime * mm] * (n_cols - 1)

    t_comp = Table(rows, colWidths=col_widths, repeatRows=1)

    style_cmds = [
        ('BACKGROUND', (0, 0), (-1, 0), COR_PRIMARIA),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, COR_BORDA),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, COR_SUAVE]),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
        ('BACKGROUND', (0, -2), (-1, -2), colors.HexColor("#EEF2FF")),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor("#EEF2FF")),
    ]

    # Destaque coluna do regime recomendado
    rec_key_map = {
        "SIMPLES NACIONAL": "SIMPLES_NACIONAL",
        "LUCRO PRESUMIDO": "LUCRO_PRESUMIDO",
        "LUCRO REAL": "LUCRO_REAL"
    }
    rec_key = rec_key_map.get(relatorio.regime_recomendado, "")
    if rec_key in regimes_ordem:
        col_idx = 1 + regimes_ordem.index(rec_key)
        style_cmds.append(('BACKGROUND', (col_idx, -2), (col_idx, -2), colors.HexColor("#D1FAE5")))
        style_cmds.append(('BACKGROUND', (col_idx, -1), (col_idx, -1), colors.HexColor("#D1FAE5")))

    t_comp.setStyle(TableStyle(style_cmds))
    elements.append(t_comp)
    elements.append(Spacer(1, 4 * mm))

    return elements
