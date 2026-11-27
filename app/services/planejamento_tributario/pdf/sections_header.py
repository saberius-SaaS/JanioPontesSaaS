"""
Componentes de cabeçalho institucional, dados do contribuinte e assinatura técnica
do Parecer de Comparativo de Regimes Tributários (CFO).
"""
from datetime import datetime
from typing import Optional, List, Dict, Any
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import Table, TableStyle, Paragraph, Spacer, HRFlowable, KeepTogether
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_RIGHT

from app.core.timezone import agora_br, para_brasilia
from .styles import COR_PRIMARIA, COR_SUAVE, COR_BORDA, format_br, format_pct


def build_cabecalho(agora: datetime, estilos: Dict[str, Any]) -> List:
    """Monta o cabeçalho institucional do escritório e data de emissão."""
    cabecalho_dados = [
        [
            Paragraph(
                "<b>JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</b><br/>"
                "<font size=7 color='#64748B'>NCE - NÚCLEO DE CONSULTORIA ESTRATÉGICA</font>",
                estilos['subtitulo']
            ),
            Paragraph(
                f"<b>PARECER DE PLANEJAMENTO TRIBUTÁRIO</b><br/>"
                f"<font size=7 color='#64748B'>Data de Emissão: {agora.strftime('%d/%m/%Y')}</font>",
                ParagraphStyle('CabDirCFO', parent=estilos['subtitulo'], alignment=TA_RIGHT)
            )
        ]
    ]
    t_cab = Table(cabecalho_dados, colWidths=[122 * mm, 60 * mm])
    t_cab.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ('TOPPADDING', (0, 0), (-1, -1), 0)
    ]))

    return [
        t_cab,
        Spacer(1, 3 * mm),
        HRFlowable(width="100%", thickness=1.5, color=COR_PRIMARIA, spaceAfter=8)
    ]


def build_dados_contribuinte(
    razao_social: str,
    cnpj: str,
    regime_atual: Optional[str],
    tipo_atividade: str,
    cnae: Optional[str],
    ano_vigencia: int,
    receita_bruta: float,
    folha_anual: float,
    fator_r: float,
    estilos: Dict[str, Any]
) -> List:
    """Monta tabela com dados do contribuinte e premissas do cálculo."""
    regime_display = regime_atual or "Não informado"
    tipo_ativ_map = {
        "COMERCIO": "Comércio",
        "INDUSTRIA": "Indústria",
        "SERVICOS_GERAIS": "Serviços Gerais",
        "SERVICOS_INTELECTUAIS": "Serviços Intelectuais / Profissões Regulamentadas",
        "SERVICOS_ANEXO_IV": "Serviços – Anexo IV (CPP Destacado)"
    }
    tipo_display = tipo_ativ_map.get(tipo_atividade, tipo_atividade)

    dados_linha1 = [
        [
            Paragraph("<b>Razão Social:</b>", estilos['texto']),
            Paragraph(razao_social, estilos['texto']),
            Paragraph("<b>CNPJ:</b>", estilos['texto']),
            Paragraph(cnpj or "Não informado", estilos['texto'])
        ],
        [
            Paragraph("<b>Regime Vigente:</b>", estilos['texto']),
            Paragraph(regime_display, estilos['texto']),
            Paragraph("<b>Tipo de Atividade:</b>", estilos['texto']),
            Paragraph(tipo_display, estilos['texto'])
        ],
        [
            Paragraph("<b>CNAE:</b>", estilos['texto']),
            Paragraph(cnae or "Não informado", estilos['texto']),
            Paragraph("<b>Ano de Vigência:</b>", estilos['texto']),
            Paragraph(f"<b>{ano_vigencia}</b>", estilos['texto'])
        ]
    ]
    t1 = Table(dados_linha1, colWidths=[28 * mm, 67 * mm, 28 * mm, 59 * mm])
    t1.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COR_SUAVE),
        ('BOX', (0, 0), (-1, -1), 0.5, COR_BORDA),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3)
    ]))

    # Premissas numéricas
    fator_r_texto = f"<b>{format_pct(fator_r * 100)}</b>"
    if receita_bruta > 4_800_000.0:
        fator_r_texto = f"<b>{format_pct(fator_r * 100)}</b> <font size=6 color='#64748B'>(Inaplicável)</font>"

    dados_premissas = [
        [
            Paragraph("<b>Receita Bruta Anual:</b>", estilos['texto']),
            Paragraph(f"<b>{format_br(receita_bruta)}</b>", estilos['texto']),
            Paragraph("<b>Folha de Salários Anual:</b>", estilos['texto']),
            Paragraph(f"<b>{format_br(folha_anual)}</b>", estilos['texto']),
            Paragraph("<b>Fator R:</b>", estilos['texto']),
            Paragraph(fator_r_texto, estilos['texto'])
        ]
    ]
    t2 = Table(dados_premissas, colWidths=[32 * mm, 32 * mm, 35 * mm, 32 * mm, 18 * mm, 33 * mm])
    t2.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#EEF2FF")),
        ('BOX', (0, 0), (-1, -1), 0.5, COR_BORDA),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3)
    ]))

    return [t1, Spacer(1, 2 * mm), t2, Spacer(1, 4 * mm)]


def build_assinatura_tecnica(agora: datetime, estilos: Dict[str, Any]) -> List:
    """Monta bloco de certificação técnica e disclaimer ao final do parecer."""
    disclaimer = (
        "<font size=6.5 color='#64748B'>"
        "<b>Nota Técnica:</b> Este parecer foi elaborado com base nos dados financeiros e contábeis informados pelo contribuinte, "
        "refletindo a legislação tributária vigente na data de emissão. As projeções não substituem a análise individualizada "
        "pelo profissional contabilista responsável. Alterações futuras na legislação ou nos dados da empresa podem alterar o cenário recomendado. "
        "Documento destinado exclusivamente a fins de planejamento tributário lícito (elisão fiscal)."
        "</font>"
    )

    dt_emissao = para_brasilia(agora) if agora else agora_br()
    data_emissao_str = dt_emissao.strftime('%d/%m/%Y às %H:%M')
    certificacao_texto = f"Emitido e certificado tecnicamente em {data_emissao_str}."

    dados_assinatura = [
        [
            Paragraph(
                f"<b>JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</b><br/>"
                f"<font size=7 color='#64748B'>NCE - Núcleo de Consultoria Estratégica</font><br/>"
                f"{certificacao_texto}",
                estilos['texto']
            )
        ]
    ]
    t_assina = Table(dados_assinatura, colWidths=[182 * mm])
    t_assina.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2)
    ]))

    return [
        Spacer(1, 2 * mm),
        KeepTogether([
            Paragraph(disclaimer, estilos['texto']),
            Spacer(1, 2 * mm),
            t_assina
        ])
    ]

