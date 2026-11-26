"""
Estilos e definições visuais para o Parecer Técnico do Comparativo de Regimes Tributários.
Reutiliza as cores institucionais Janio Pontes SaaS.
"""
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT, TA_JUSTIFY

# Cores institucionais (mesmo padrão do parecer de Reforma Tributária)
COR_PRIMARIA = colors.HexColor("#1C3051")     # Navy
COR_DESTAQUE = colors.HexColor("#312E81")     # Indigo Deep
COR_SUAVE = colors.HexColor("#F8FAFC")        # Fundo claro
COR_BORDA = colors.HexColor("#CBD5E1")        # Cinza de borda
COR_VERDE = colors.HexColor("#065F46")        # Emerald (economia)
COR_ALERTA = colors.HexColor("#991B1B")       # Rose/Red (aumento)
COR_OURO = colors.HexColor("#92400E")         # Amber (destaque premium)
COR_AZUL_INFO = colors.HexColor("#1E40AF")    # Azul informativo


def format_br(val: float) -> str:
    """Formata valor float no padrão monetário brasileiro R$ 0.000,00."""
    return f"R$ {val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def format_pct(val: float) -> str:
    """Formata percentual no padrão brasileiro (ex: 12,35%)."""
    return f"{val:.2f}%".replace(".", ",")


def get_pdf_styles():
    """Retorna o dicionário de estilos ReportLab padronizados do parecer comparativo."""
    styles = getSampleStyleSheet()

    return {
        'titulo': ParagraphStyle(
            'TituloDocCFO',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=14,
            leading=17,
            textColor=COR_PRIMARIA,
            alignment=TA_LEFT
        ),
        'subtitulo': ParagraphStyle(
            'SubTituloDocCFO',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#475569"),
            alignment=TA_LEFT
        ),
        'secao': ParagraphStyle(
            'SecaoTituloCFO',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=11,
            leading=14,
            textColor=COR_DESTAQUE,
            spaceAfter=4
        ),
        'subsecao': ParagraphStyle(
            'SubsecaoCFO',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=9,
            leading=12,
            textColor=COR_PRIMARIA,
            spaceAfter=2
        ),
        'texto': ParagraphStyle(
            'TextoNormalCFO',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=8.5,
            leading=11.5,
            textColor=colors.HexColor("#1E293B"),
            alignment=TA_JUSTIFY
        ),
        'texto_destaque': ParagraphStyle(
            'TextoDestaqueCFO',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=9,
            leading=12,
            textColor=COR_VERDE,
            alignment=TA_LEFT
        ),
        'nota_rodape': ParagraphStyle(
            'NotaRodapeCFO',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=6.5,
            leading=8.5,
            textColor=colors.HexColor("#64748B"),
            alignment=TA_LEFT
        ),
        'tabela_th': ParagraphStyle(
            'TabelaTHCFO',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=8,
            leading=10,
            textColor=colors.white,
            alignment=TA_CENTER
        ),
        'tabela_td': ParagraphStyle(
            'TabelaTDCFO',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor("#1E293B"),
            alignment=TA_LEFT
        ),
        'tabela_td_dir': ParagraphStyle(
            'TabelaTDDirCFO',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor("#1E293B"),
            alignment=TA_RIGHT
        ),
        'tabela_td_centro': ParagraphStyle(
            'TabelaTDCentroCFO',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor("#1E293B"),
            alignment=TA_CENTER
        ),
        'veredito': ParagraphStyle(
            'VereditoCFO',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=10,
            leading=13,
            textColor=COR_VERDE,
            alignment=TA_CENTER,
            spaceAfter=4
        ),
    }
