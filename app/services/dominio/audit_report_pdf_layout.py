"""
Componentes de layout ReportLab para o Relatório PDF de Auditoria Preventiva Domínio.
Isola estilos, cabeçalho/rodapé institucional, índice executivo por empresa e cabeçalho
visual de cada empresa para manter os arquivos enxutos e modulares.
"""
from decimal import Decimal
from typing import Any, Dict, List, Tuple
from xml.sax.saxutils import escape

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle
except ImportError:  # pragma: no cover
    colors = None
    A4 = None
    ParagraphStyle = None
    getSampleStyleSheet = None
    mm = None
    Paragraph = None
    Spacer = None
    Table = None
    TableStyle = None


def fmt_brl(valor: Any) -> str:
    try:
        num = Decimal(str(valor or 0))
    except Exception:
        num = Decimal("0.00")
    s = f"{num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def make_p(text: Any, style: Any) -> Any:
    return Paragraph(escape(str(text or "-")), style)


def draw_chrome(canvas_obj: Any, doc: Any, competencia: str, depto_label: str, gerado_em: str) -> None:
    canvas_obj.saveState()
    w, h = A4
    canvas_obj.setFillColor(colors.HexColor("#0F172A"))
    canvas_obj.rect(0, h - 18 * mm, w, 18 * mm, stroke=0, fill=1)
    canvas_obj.setFillColor(colors.white)
    canvas_obj.setFont("Helvetica-Bold", 10)
    canvas_obj.drawString(14 * mm, h - 8.5 * mm, "JANIO PONTES CONTABILIDADE  |  AUDITORIA PREVENTIVA DOMÍNIO")
    canvas_obj.setFont("Helvetica", 8)
    canvas_obj.setFillColor(colors.HexColor("#CBD5E1"))
    canvas_obj.drawString(
        14 * mm,
        h - 13.5 * mm,
        f"Competência: {competencia}   •   Departamento: {depto_label}   •   Emissão: {gerado_em}",
    )

    canvas_obj.setStrokeColor(colors.HexColor("#E2E8F0"))
    canvas_obj.setLineWidth(0.5)
    canvas_obj.line(14 * mm, 12 * mm, w - 14 * mm, 12 * mm)
    canvas_obj.setFillColor(colors.HexColor("#64748B"))
    canvas_obj.setFont("Helvetica", 7.5)
    canvas_obj.drawString(14 * mm, 7.5 * mm, "Relatório Técnico Interno — Uso exclusivo das equipes de trabalho")
    canvas_obj.drawRightString(w - 14 * mm, 7.5 * mm, f"Página {canvas_obj.getPageNumber()}")
    canvas_obj.restoreState()


def build_styles() -> Dict[str, Any]:
    base = getSampleStyleSheet()
    return {
        "h1": ParagraphStyle("JP_H1", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=colors.HexColor("#0F172A")),
        "h2": ParagraphStyle("JP_H2", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=colors.HexColor("#0F172A")),
        "emp_title": ParagraphStyle("JP_EMP_T", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=11.5, leading=14.5, textColor=colors.white),
        "emp_sub": ParagraphStyle("JP_EMP_S", parent=base["Normal"], fontName="Helvetica", fontSize=8, leading=10.5, textColor=colors.HexColor("#CBD5E1")),
        "body": ParagraphStyle("JP_Body", parent=base["Normal"], fontName="Helvetica", fontSize=8.5, leading=11.5, textColor=colors.HexColor("#334155")),
        "small": ParagraphStyle("JP_Small", parent=base["Normal"], fontName="Helvetica", fontSize=7.5, leading=10, textColor=colors.HexColor("#475569")),
        "th": ParagraphStyle("JP_TH", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=7.5, leading=9.5, textColor=colors.white),
        "td": ParagraphStyle("JP_TD", parent=base["Normal"], fontName="Helvetica", fontSize=7.2, leading=9.5, textColor=colors.HexColor("#1E293B")),
        "td_bold": ParagraphStyle("JP_TDB", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=7.3, leading=9.5, textColor=colors.HexColor("#0F172A")),
        "td_mono": ParagraphStyle("JP_TDM", parent=base["Normal"], fontName="Courier", fontSize=6.8, leading=8.8, textColor=colors.HexColor("#334155")),
        "kpi_lbl": ParagraphStyle("JP_KL", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=7, leading=9, textColor=colors.HexColor("#64748B")),
        "kpi_val": ParagraphStyle("JP_KV", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=colors.HexColor("#0F172A")),
        "emp_kpi_lbl": ParagraphStyle("JP_EKL", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=6.8, leading=8.5, textColor=colors.HexColor("#64748B")),
        "emp_kpi_val": ParagraphStyle("JP_EKV", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=9.5, leading=12, textColor=colors.HexColor("#0F172A")),
    }


def build_indice_empresas_table(
    resumo_empresas: List[Tuple[str, str, str, str, int, int, Decimal]],
    st: Dict[str, Any],
) -> List[Any]:
    """Tabela de índice no Sumário Executivo com os totais por empresa."""
    elems: List[Any] = []
    elems.append(make_p("Resumo por Empresa (Cada empresa inicia em nova página)", st["h2"]))
    elems.append(Spacer(1, 2 * mm))

    rows: List[List[Any]] = [[
        make_p("Empresa (Cód. Domínio)", st["th"]),
        make_p("CNPJ", st["th"]),
        make_p("Regime", st["th"]),
        make_p("Achados", st["th"]),
        make_p("Críticos", st["th"]),
        make_p("Impacto Estimado", st["th"]),
    ]]
    total_achados = 0
    total_criticos = 0
    total_impacto = Decimal("0.00")

    for razao, codi_emp, cnpj, regime, qtd, crit, imp in resumo_empresas:
        total_achados += qtd
        total_criticos += crit
        total_impacto += imp
        rows.append([
            make_p(f"{razao}  (Cód.: {codi_emp})", st["td_bold"]),
            make_p(cnpj, st["td"]),
            make_p(regime, st["td"]),
            make_p(str(qtd), st["td"]),
            make_p(str(crit), st["td_bold"] if crit > 0 else st["td"]),
            make_p(fmt_brl(imp), st["td"]),
        ])

    rows.append([
        make_p("TOTAL GERAL", st["td_bold"]),
        make_p("-", st["td"]),
        make_p("-", st["td"]),
        make_p(str(total_achados), st["td_bold"]),
        make_p(str(total_criticos), st["td_bold"]),
        make_p(fmt_brl(total_impacto), st["td_bold"]),
    ])

    t = Table(
        rows,
        colWidths=[70 * mm, 32 * mm, 26 * mm, 14 * mm, 14 * mm, 26 * mm],
        repeatRows=1,
    )
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    elems.append(t)
    return elems


def build_empresa_header(
    *,
    razao: str,
    codi_emp: Any,
    cnpj: str,
    regime: str,
    qtd_achados: int,
    qtd_criticos: int,
    deptos_label: str,
    impacto_emp: Decimal,
    st: Dict[str, Any],
) -> List[Any]:
    """Cabeçalho institucional completo da empresa com resumo próprio."""
    elems: List[Any] = []
    top = Table(
        [[
            make_p(razao, st["emp_title"]),
            make_p(f"Cód. Domínio: {codi_emp}", st["emp_sub"]),
        ], [
            make_p(f"CNPJ: {cnpj}   •   Regime: {regime}", st["emp_sub"]),
            make_p(f"Deptos.: {deptos_label}", st["emp_sub"]),
        ]],
        colWidths=[126 * mm, 56 * mm],
    )
    top.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0F172A")),
        ("LINEBELOW", (0, -1), (-1, -1), 2.0, colors.HexColor("#0284C7")),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, 0), 7),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 2),
        ("TOPPADDING", (0, 1), (-1, 1), 1),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    elems.append(top)

    kpis = Table(
        [
            [
                make_p("INCONSISTÊNCIAS", st["emp_kpi_lbl"]),
                make_p("ACHADOS CRÍTICOS", st["emp_kpi_lbl"]),
                make_p("DEPARTAMENTOS", st["emp_kpi_lbl"]),
                make_p("IMPACTO DA EMPRESA", st["emp_kpi_lbl"]),
            ],
            [
                make_p(str(qtd_achados), st["emp_kpi_val"]),
                make_p(str(qtd_criticos), st["emp_kpi_val"]),
                make_p(deptos_label, st["emp_kpi_val"]),
                make_p(fmt_brl(impacto_emp), st["emp_kpi_val"]),
            ],
        ],
        colWidths=[36 * mm, 36 * mm, 64 * mm, 46 * mm],
    )
    kpis.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E2E8F0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    elems.append(kpis)
    elems.append(Spacer(1, 4 * mm))
    return elems
