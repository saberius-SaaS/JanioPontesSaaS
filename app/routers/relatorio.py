from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from typing import Optional
import io
import os
import logging
from datetime import date

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
)
from reportlab.lib.enums import TA_CENTER, TA_RIGHT

from app import models
from app.database import get_db
from app.api.deps import require_login
from app.core.timezone import agora_br

logger = logging.getLogger(__name__)
router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

CAMPOS_DISPONIVEIS = [
    {"key": "razao_social", "label": "Razão Social", "attr": "cliente"},
    {"key": "cnpj", "label": "CNPJ", "attr": "cnpj"},
    {"key": "telefone", "label": "Telefone", "attr": "telefone"},
    {"key": "regime", "label": "Regime Tributário", "attr": "regime"},
    {"key": "email", "label": "E-mail", "attr": "email"},
    {"key": "data_entrada", "label": "Data de Entrada", "attr": "data_entrada"},
    {"key": "nivel", "label": "Nível Prioridade", "attr": "nivel"},
    {"key": "canal_entrega", "label": "Canal de Entrega", "attr": "canal_entrega"},
]

CAMPO_MAP = {c["key"]: c for c in CAMPOS_DISPONIVEIS}


@router.get("/relatorios", response_class=HTMLResponse)
async def relatorios_page(
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login),
):
    if current_user.nivel not in ["ADMIN", "MASTER"]:
        return RedirectResponse(url="/", status_code=303)

    clientes = (
        db.query(models.Cliente)
        .filter(
            models.Cliente.tenant_id == current_user.tenant_id,
            models.Cliente.status == "ATIVO",
        )
        .all()
    )
    regimes = sorted({c.regime for c in clientes if c.regime})
    total_ativos = len(clientes)

    return templates.TemplateResponse(
        request=request,
        name="relatorios.html",
        context={
            "request": request,
            "user": current_user,
            "campos": CAMPOS_DISPONIVEIS,
            "regimes": regimes,
            "total_ativos": total_ativos,
            "chatwoot_token": getattr(request.state, "chatwoot_token", ""),
            "chatwoot_base_url": getattr(request.state, "chatwoot_base_url", ""),
        },
    )


@router.post("/relatorios/contagem")
async def relatorios_contagem(
    request: Request,
    regime: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login),
):
    """HTMX endpoint: retorna contagem de clientes para o filtro selecionado."""
    if current_user.nivel not in ["ADMIN", "MASTER"]:
        return HTMLResponse("")

    query = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id,
        models.Cliente.status == "ATIVO",
    )
    if regime:
        query = query.filter(models.Cliente.regime == regime)

    total = query.count()
    label_regime = f' ({regime})' if regime else ''
    return HTMLResponse(
        f'<span class="text-lg font-bold text-indigo-400">{total}</span>'
        f'<span class="text-sm text-slate-400 ml-1">clientes ativos{label_regime} serão incluídos</span>'
    )


@router.post("/relatorios/gerar-pdf")
async def gerar_relatorio_pdf(
    request: Request,
    campos: list[str] = Form(...),
    regime: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login),
):
    if current_user.nivel not in ["ADMIN", "MASTER"]:
        return RedirectResponse(url="/", status_code=303)

    # Validar campos selecionados
    campos_validos = [c for c in campos if c in CAMPO_MAP]
    if not campos_validos:
        return RedirectResponse(url="/relatorios", status_code=303)

    # Query
    query = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id,
        models.Cliente.status == "ATIVO",
    )
    if regime:
        query = query.filter(models.Cliente.regime == regime)

    clientes = query.order_by(models.Cliente.cliente).all()

    # Gerar PDF
    buffer = io.BytesIO()
    orientacao = landscape(A4) if len(campos_validos) > 4 else A4
    doc = SimpleDocTemplate(
        buffer,
        pagesize=orientacao,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )

    styles = getSampleStyleSheet()
    elements = []

    # --- Cabeçalho com logo ---
    logo_path = os.path.join("app", "static", "logo.jpg")
    agora = agora_br()
    data_geracao = agora.strftime("%d/%m/%Y às %H:%M")
    filtro_texto = f"Regime: {regime}" if regime else "Todos os regimes"

    if os.path.exists(logo_path):
        logo = Image(logo_path, width=40 * mm, height=15 * mm)
        logo.hAlign = "LEFT"
    else:
        logo = Paragraph("", styles["Normal"])

    style_title = styles["Title"].clone("header_title")
    style_title.fontSize = 14
    style_title.leading = 18
    style_title.textColor = colors.HexColor("#1C3051")

    style_sub = styles["Normal"].clone("header_sub")
    style_sub.fontSize = 9
    style_sub.textColor = colors.HexColor("#64748b")
    style_sub.alignment = TA_RIGHT

    titulo = Paragraph("Relatório de Clientes", style_title)
    subtitulo = Paragraph(
        f"Gerado em {data_geracao}<br/>{filtro_texto} — {len(clientes)} cliente(s)",
        style_sub,
    )

    page_width = orientacao[0] - 30 * mm
    header_table = Table(
        [[logo, titulo, subtitulo]],
        colWidths=[45 * mm, page_width - 45 * mm - 80 * mm, 80 * mm],
    )
    header_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.append(header_table)

    # Linha divisória
    div_table = Table([[""]], colWidths=[page_width])
    div_table.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 1.5, colors.HexColor("#6366f1")),
    ]))
    elements.append(div_table)
    elements.append(Spacer(1, 6 * mm))

    # --- Tabela de dados ---
    headers = [CAMPO_MAP[c]["label"] for c in campos_validos]

    style_header = styles["Normal"].clone("cell_header")
    style_header.fontSize = 8
    style_header.textColor = colors.white
    style_header.fontName = "Helvetica-Bold"
    style_header.alignment = TA_CENTER

    style_cell = styles["Normal"].clone("cell_normal")
    style_cell.fontSize = 7.5
    style_cell.leading = 10
    style_cell.wordWrap = "CJK"

    header_row = [Paragraph(h, style_header) for h in headers]
    data_rows = [header_row]

    for cli in clientes:
        row = []
        for campo_key in campos_validos:
            attr = CAMPO_MAP[campo_key]["attr"]
            valor = getattr(cli, attr, None)
            if valor is None:
                valor = "—"
            elif isinstance(valor, date):
                valor = valor.strftime("%d/%m/%Y")
            elif campo_key == "nivel":
                niveis = {1: "Normal", 2: "Prioritário", 3: "VIP"}
                valor = niveis.get(valor, str(valor))
            else:
                valor = str(valor)
            row.append(Paragraph(valor, style_cell))
        data_rows.append(row)

    # Larguras proporcionais
    n_cols = len(campos_validos)
    col_width = page_width / n_cols
    col_widths = [col_width] * n_cols

    # Dar mais espaço para campos textuais longos
    WIDE_FIELDS = {"razao_social", "email", "telefone"}
    wide_count = sum(1 for c in campos_validos if c in WIDE_FIELDS)
    narrow_count = n_cols - wide_count
    if wide_count > 0 and narrow_count > 0:
        narrow_w = page_width * 0.12
        wide_w = (page_width - narrow_w * narrow_count) / wide_count
        col_widths = [
            wide_w if c in WIDE_FIELDS else narrow_w for c in campos_validos
        ]

    table = Table(data_rows, colWidths=col_widths, repeatRows=1)

    # Estilo da tabela
    table_style = [
        # Header
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1C3051")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        # Body
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 7.5),
        ("TOPPADDING", (0, 1), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
    ]

    # Zebra stripes
    for i in range(1, len(data_rows)):
        if i % 2 == 0:
            table_style.append(
                ("BACKGROUND", (0, i), (-1, i), colors.HexColor("#f1f5f9"))
            )

    table.setStyle(TableStyle(table_style))
    elements.append(table)

    # --- Rodapé ---
    def add_page_number(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#94a3b8"))
        page_num = f"Página {doc.page}"
        canvas.drawRightString(
            orientacao[0] - 15 * mm, 10 * mm, page_num
        )
        canvas.drawString(
            15 * mm, 10 * mm, "Janio Pontes — Sistema de Gestão"
        )
        canvas.restoreState()

    doc.build(elements, onFirstPage=add_page_number, onLaterPages=add_page_number)
    buffer.seek(0)

    hoje_str = agora.strftime("%Y-%m-%d")
    filename = f"relatorio_clientes_{hoje_str}.pdf"

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
