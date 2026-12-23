"""Exportação da DRE Contábil para PDF (ReportLab)."""
from __future__ import annotations

import io
from typing import Dict

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
except ImportError:
    SimpleDocTemplate = None


def _formatar_brl(valor: float) -> str:
    """Formata número no padrão brasileiro sem símbolo R$."""
    s = f"{abs(valor):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _formatar_data_br(data_iso: str) -> str:
    """Converte data ISO (YYYY-MM-DD) para padrão brasileiro (DD/MM/AAAA)."""
    if not data_iso or len(data_iso) < 10:
        return data_iso or ""
    partes = data_iso[:10].split("-")
    if len(partes) == 3:
        return f"{partes[2]}/{partes[1]}/{partes[0]}"
    return data_iso


def exportar_dre_contabil_pdf(
    dados: Dict,
    titulo_empresa: str = "JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA",
) -> bytes:
    """Exporta a DRE Contábil para PDF em paisagem (ReportLab)."""
    if SimpleDocTemplate is None:
        raise RuntimeError("Biblioteca reportlab não disponível neste ambiente.")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    st_titulo = ParagraphStyle(
        "DreTitulo",
        parent=styles["Title"],
        fontSize=13,
        leading=16,
        spaceAfter=4,
        alignment=1,
        textColor=colors.HexColor("#0f172a"),
    )
    st_sub_esq = ParagraphStyle(
        "DreSubEsq",
        parent=styles["Normal"],
        fontSize=10,
        leading=12,
        fontName="Helvetica-Bold",
        textColor=colors.HexColor("#0f172a"),
    )
    st_sub_dir = ParagraphStyle(
        "DreSubDir",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11,
        alignment=2,
        textColor=colors.HexColor("#475569"),
    )

    periodo = dados.get("periodo", {})
    inicio_br = _formatar_data_br(periodo.get("inicio", ""))
    fim_br = _formatar_data_br(periodo.get("fim", ""))
    regime = dados.get("regime", "competencia").capitalize()
    cab_info = Table(
        [[
            Paragraph("DRE GERENCIAL", st_sub_esq),
            Paragraph(f"Período: {inicio_br} a {fim_br} | Regime: {regime} | Valores em R$", st_sub_dir),
        ]],
        colWidths=[90 * mm, 179 * mm],
    )
    cab_info.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story = [
        Paragraph(titulo_empresa, st_titulo),
        cab_info,
        Spacer(1, 8),
    ]

    cabecalho = [["Código", "Conta Contábil", "Tipo", "Saldo Anterior", "Débito", "Crédito", "Saldo Atual"]]
    rows = list(cabecalho)
    estilos_linhas = []

    for idx, ln in enumerate(dados.get("linhas", []), start=1):
        indent = "   " * min(ln.get("nivel", 0), 5)
        sa_txt = f"{_formatar_brl(ln['saldo_anterior'])} {ln['dc_anterior']}".strip()
        sat_txt = f"{_formatar_brl(ln['saldo_atual'])} {ln['dc_atual']}".strip()
        rows.append([
            ln["codigo"],
            f"{indent}{ln['nome']}"[:68],
            (ln.get("tipo") or "").upper()[:10],
            sa_txt,
            _formatar_brl(ln["debito"]) if ln["debito"] else "-",
            _formatar_brl(ln["credito"]) if ln["credito"] else "-",
            sat_txt,
        ])
        if ln.get("is_sintetica"):
            bg = "#e2e8f0" if ln.get("nivel", 0) == 0 else "#f1f5f9"
            estilos_linhas.append(("BACKGROUND", (0, idx), (-1, idx), colors.HexColor(bg)))
            estilos_linhas.append(("FONTNAME", (0, idx), (-1, idx), "Helvetica-Bold"))

    tot = dados.get("totais", {})
    idx_tot = len(rows)
    rows.append([
        "",
        "TOTAIS DO PERÍODO (DÉBITO / CRÉDITO)",
        "",
        "",
        _formatar_brl(tot.get("debito", 0.0)),
        _formatar_brl(tot.get("credito", 0.0)),
        "",
    ])
    estilos_linhas.append(("BACKGROUND", (0, idx_tot), (-1, idx_tot), colors.HexColor("#0f172a")))
    estilos_linhas.append(("TEXTCOLOR", (0, idx_tot), (-1, idx_tot), colors.white))
    estilos_linhas.append(("FONTNAME", (0, idx_tot), (-1, idx_tot), "Helvetica-Bold"))

    col_widths = [26 * mm, 108 * mm, 24 * mm, 30 * mm, 26 * mm, 26 * mm, 30 * mm]
    tbl = Table(rows, colWidths=col_widths, repeatRows=1)
    base_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
        ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    tbl.setStyle(TableStyle(base_style + estilos_linhas))
    story.append(tbl)

    res = dados.get("resumo", {})
    story.append(Spacer(1, 10))
    res_rows = [
        ["Resumo do Resultado do Período", "Valor (R$)"],
        ["Receita Bruta", _formatar_brl(res.get("receita_bruta", 0.0))],
        ["(-) Deduções", _formatar_brl(res.get("deducoes", 0.0))],
        ["(=) Receita Líquida", _formatar_brl(res.get("receita_liquida", 0.0))],
        ["(-) Custos", _formatar_brl(res.get("custos", 0.0))],
        ["(-) Despesas", _formatar_brl(res.get("despesas", 0.0))],
        ["(-) Impostos", _formatar_brl(res.get("impostos", 0.0))],
        ["(=) Resultado Líquido", _formatar_brl(res.get("resultado_liquido", 0.0))],
    ]
    res_tbl = Table(res_rows, colWidths=[90 * mm, 38 * mm], hAlign="RIGHT")
    res_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e2e8f0")),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
            ]
        )
    )
    story.append(res_tbl)

    doc.build(story)
    return buf.getvalue()
