"""
Estilos e definições visuais para o Parecer Técnico Executivo da Reforma Tributária.
"""
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT, TA_JUSTIFY


# Cores institucionais Janio Pontes SaaS (Design System 60-30-10)
COR_PRIMARIA = colors.HexColor("#0F172A")     # Grafite Profundo
COR_DESTAQUE = colors.HexColor("#1D4ED8")     # Azul Safira
COR_SUAVE = colors.HexColor("#F8FAFC")        # Fundo claro
COR_BORDA = colors.HexColor("#CBD5E1")        # Cinza de borda
COR_VERDE = colors.HexColor("#065F46")        # Emerald
COR_ALERTA = colors.HexColor("#991B1B")       # Rose/Red


def format_br(val: float) -> str:
    """Formata valor float no padrão monetário brasileiro R$ 0.000,00."""
    return f"R$ {val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def get_pdf_styles():
    """Retorna o dicionário de estilos ReportLab padronizados do parecer."""
    styles = getSampleStyleSheet()

    return {
        'titulo': ParagraphStyle(
            'TituloDoc',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=15,
            leading=18,
            textColor=COR_PRIMARIA,
            alignment=TA_LEFT
        ),
        'subtitulo': ParagraphStyle(
            'SubTituloDoc',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#475569"),
            alignment=TA_LEFT
        ),
        'secao': ParagraphStyle(
            'SecaoTitulo',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=11,
            leading=14,
            textColor=COR_DESTAQUE,
            spaceAfter=4
        ),
        'texto': ParagraphStyle(
            'TextoNormal',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=8.5,
            leading=11.5,
            textColor=colors.HexColor("#1E293B"),
            alignment=TA_JUSTIFY
        ),
        'tabela_th': ParagraphStyle(
            'TabelaTH',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=8,
            leading=10,
            textColor=colors.white,
            alignment=TA_CENTER
        ),
        'tabela_td': ParagraphStyle(
            'TabelaTD',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor("#1E293B"),
            alignment=TA_LEFT
        ),
        'tabela_td_dir': ParagraphStyle(
            'TabelaTDDir',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor("#1E293B"),
            alignment=TA_RIGHT
        ),
    }
