"""
Componentes de cabeçalho, dados do contribuinte e homologação do parecer em PDF.
"""
from datetime import datetime
from typing import Optional, List
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import Table, TableStyle, Paragraph, Spacer, HRFlowable, KeepTogether
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_RIGHT, TA_CENTER

from app.core.timezone import agora_br, para_brasilia
from .styles import COR_PRIMARIA, COR_SUAVE, COR_BORDA


def build_cabecalho(agora: datetime, versao_parecer: int, estilo_subtitulo: ParagraphStyle) -> List:
    """Monta o cabeçalho institucional e número do parecer."""
    cabecalho_dados = [
        [
            Paragraph(
                "<b>JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</b><br/>"
                "<font size=7 color='#64748B'>NCE - NÚCLEO DE CONSULTORIA ESTRATÉGICA</font>",
                estilo_subtitulo
            ),
            Paragraph(
                f"<b>PARECER TÉCNICO Nº {versao_parecer:03d}/{agora.year}</b><br/>"
                f"<font size=7 color='#64748B'>Data de Emissão: {agora.strftime('%d/%m/%Y')}</font>",
                ParagraphStyle('CabDir', parent=estilo_subtitulo, alignment=TA_RIGHT)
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


def build_dados_cliente(
    razao_social: str,
    cnpj: str,
    regime_atual: str,
    cnae: Optional[str],
    setor: Optional[str],
    estilo_texto: ParagraphStyle
) -> List:
    """Monta a tabela com razão social, CNPJ, regime e benefício setorial do CNAE."""
    cnae_formatado = "Não informado / Geral"
    if cnae:
        from app.services.reforma_tributaria.sector_rules_engine import SectorRulesEngine
        regras = SectorRulesEngine.obter_regras_setor(setor, cnae=cnae)
        reducao = float(regras.get("percentual_reducao", 0.0) or 0.0)
        nome_setor = regras.get("nome", "")
        if reducao > 0:
            cnae_formatado = f"<b>{cnae}</b> — {nome_setor} (-{reducao:.0f}%)"
        elif nome_setor and "Geral" not in nome_setor:
            cnae_formatado = f"<b>{cnae}</b> — {nome_setor}"
        else:
            cnae_formatado = f"<b>{cnae}</b>"
    elif setor and setor != "GERAL":
        from app.services.reforma_tributaria.sector_rules_engine import SectorRulesEngine
        regras = SectorRulesEngine.obter_regras_setor(setor)
        reducao = float(regras.get("percentual_reducao", 0.0) or 0.0)
        nome_setor = regras.get("nome", setor)
        if reducao > 0:
            cnae_formatado = f"{nome_setor} (-{reducao:.0f}%)"
        else:
            cnae_formatado = nome_setor

    dados_cliente = [
        [
            Paragraph("<b>Razão Social:</b>", estilo_texto), Paragraph(razao_social, estilo_texto),
            Paragraph("<b>CNPJ:</b>", estilo_texto), Paragraph(cnpj or "Não informado", estilo_texto)
        ],
        [
            Paragraph("<b>Regime Vigente:</b>", estilo_texto), Paragraph(regime_atual, estilo_texto),
            Paragraph("<b>CNAE Principal:</b>", estilo_texto), Paragraph(cnae_formatado, estilo_texto)
        ]
    ]
    t_cliente = Table(dados_cliente, colWidths=[25 * mm, 70 * mm, 25 * mm, 62 * mm])
    t_cliente.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COR_SUAVE),
        ('BOX', (0, 0), (-1, -1), 0.5, COR_BORDA),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3)
    ]))

    return [t_cliente, Spacer(1, 5 * mm)]


def build_homologacao(
    homologado_por: Optional[str],
    homologado_em: Optional[datetime],
    agora: datetime,
    estilo_texto: ParagraphStyle
) -> List:
    """Monta o bloco de assinatura técnica e termo de responsabilidade."""
    if homologado_por:
        dt_h = para_brasilia(homologado_em) if homologado_em else agora_br()
        data_h_str = dt_h.strftime('%d/%m/%Y às %H:%M')
        homologa_texto = f"Homologado e certificado tecnicamente por <b>{homologado_por}</b> em {data_h_str}."
        dados_assinatura = [
            [
                Paragraph(
                    f"<b>JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</b><br/>"
                    f"<font size=7 color='#64748B'>NCE - Núcleo de Consultoria Estratégica</font><br/>"
                    f"{homologa_texto}",
                    estilo_texto
                )
            ]
        ]
        t_assina = Table(dados_assinatura, colWidths=[182 * mm])
        t_assina.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 8)
        ]))
    else:
        homologa_texto = "Parecer Técnico emitido para planejamento tributário e avaliação estratégica."
        dados_assinatura = [
            [
                Paragraph(
                    f"<b>JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</b><br/>"
                    f"<font size=7 color='#64748B'>NCE - Núcleo de Consultoria Estratégica</font><br/>"
                    f"{homologa_texto}",
                    estilo_texto
                ),
                Paragraph(
                    "__________________________________________<br/><b>Responsável Técnico / CRC</b>",
                    ParagraphStyle('Assina', parent=estilo_texto, alignment=TA_CENTER)
                )
            ]
        ]
        t_assina = Table(dados_assinatura, colWidths=[105 * mm, 77 * mm])
        t_assina.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
            ('TOPPADDING', (0, 0), (-1, -1), 8)
        ]))

    return [Spacer(1, 4 * mm), KeepTogether([t_assina])]
