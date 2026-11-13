"""
Gerador de PDF Oficial: Relatório Mensal das Receitas Brutas (Resolução CGSN nº 140/2018).
Estrutura idêntica ao modelo oficial exigido pela Receita Federal do Brasil para o MEI.
"""
import io
from decimal import Decimal
from typing import Dict, Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether
)
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT, TA_JUSTIFY


class MeiRelatorioCgsnPdfService:
    @classmethod
    def gerar_pdf(
        cls,
        razao_social: str,
        cnpj: str,
        competencia_formatada: str,
        totais_quadrantes: Dict[str, Decimal],
        cidade: str = "Uberaba - MG",
        data_emissao_str: str = ""
    ) -> bytes:
        """
        Gera os bytes do documento PDF oficial do Relatório Mensal de Receitas Brutas.
        """
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=15 * mm,
            rightMargin=15 * mm,
            topMargin=15 * mm,
            bottomMargin=15 * mm
        )

        styles = getSampleStyleSheet()
        
        # Estilos Customizados
        style_title = ParagraphStyle(
            "CgsnTitle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#0f172a")
        )
        style_subtitle = ParagraphStyle(
            "CgsnSubtitle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#475569")
        )
        style_cell = ParagraphStyle(
            "CgsnCell",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#1e293b")
        )
        style_cell_bold = ParagraphStyle(
            "CgsnCellBold",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#0f172a")
        )
        style_num = ParagraphStyle(
            "CgsnNum",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=10,
            alignment=TA_RIGHT,
            textColor=colors.HexColor("#0f172a")
        )
        style_nota = ParagraphStyle(
            "CgsnNota",
            parent=styles["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=7.5,
            leading=9.5,
            alignment=TA_JUSTIFY,
            textColor=colors.HexColor("#334155")
        )

        story = []

        # 1. Cabeçalho Institucional Oficial
        story.append(Paragraph("RESOLUÇÃO CGSN Nº 140/2018 — ANEXO X", style_subtitle))
        story.append(Paragraph("RELATÓRIO MENSAL DAS RECEITAS BRUTAS", style_title))
        story.append(Spacer(1, 4 * mm))

        # 2. Dados da Empresa e Período de Apuração
        info_data = [
            [
                Paragraph("<b>CNPJ:</b> " + (cnpj or "Não informado"), style_cell),
                Paragraph("<b>PERÍODO DE APURAÇÃO:</b> " + competencia_formatada, style_cell_bold)
            ],
            [
                Paragraph("<b>NOME EMPRESARIAL:</b> " + (razao_social or ""), style_cell),
                ""
            ]
        ]
        t_info = Table(info_data, colWidths=[120 * mm, 60 * mm])
        t_info.setStyle(TableStyle([
            ("SPAN", (0, 1), (1, 1)),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#94a3b8")),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
            ("PADDING", (0, 0), (-1, -1), 4),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(t_info)
        story.append(Spacer(1, 4 * mm))

        # Valores
        c_sem = totais_quadrantes.get("comercio_sem_nf", Decimal("0.00"))
        c_com = totais_quadrantes.get("comercio_com_nf", Decimal("0.00"))
        c_tot = c_sem + c_com

        i_sem = totais_quadrantes.get("industria_sem_nf", Decimal("0.00"))
        i_com = totais_quadrantes.get("industria_com_nf", Decimal("0.00"))
        i_tot = i_sem + i_com

        s_sem = totais_quadrantes.get("servico_sem_nf", Decimal("0.00"))
        s_com = totais_quadrantes.get("servico_com_nf", Decimal("0.00"))
        s_tot = s_sem + s_com

        total_geral = c_tot + i_tot + s_tot

        def fmt(v: Decimal) -> str:
            return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        # 3. Tabela Oficial dos 6 Quadrantes Legais
        table_rows = [
            # Header Tabela
            [
                Paragraph("<b>DISCRIMINAÇÃO DAS RECEITAS BRUTAS</b>", style_cell_bold),
                Paragraph("<b>VALOR (R$)</b>", ParagraphStyle("HdrR", parent=style_cell_bold, alignment=TA_RIGHT))
            ],
            # SEÇÃO I - COMÉRCIO
            [Paragraph("<b>I - REVENDA DE MERCADORIAS (COMÉRCIO)</b>", style_cell_bold), ""],
            [Paragraph("&nbsp;&nbsp;&nbsp;&nbsp;a) com dispensa de emissão de documento fiscal", style_cell), Paragraph(fmt(c_sem), style_num)],
            [Paragraph("&nbsp;&nbsp;&nbsp;&nbsp;b) com emissão de documento fiscal", style_cell), Paragraph(fmt(c_com), style_num)],
            [Paragraph("<b>Total das receitas com revenda de mercadorias (a + b)</b>", style_cell_bold), Paragraph(fmt(c_tot), style_num)],

            # SEÇÃO II - INDÚSTRIA
            [Paragraph("<b>II - VENDA DE PRODUTOS INDUSTRIALIZADOS (INDÚSTRIA)</b>", style_cell_bold), ""],
            [Paragraph("&nbsp;&nbsp;&nbsp;&nbsp;c) com dispensa de emissão de documento fiscal", style_cell), Paragraph(fmt(i_sem), style_num)],
            [Paragraph("&nbsp;&nbsp;&nbsp;&nbsp;d) com emissão de documento fiscal", style_cell), Paragraph(fmt(i_com), style_num)],
            [Paragraph("<b>Total das receitas com venda de produtos industrializados (c + d)</b>", style_cell_bold), Paragraph(fmt(i_tot), style_num)],

            # SEÇÃO III - SERVIÇOS
            [Paragraph("<b>III - PRESTAÇÃO DE SERVIÇOS</b>", style_cell_bold), ""],
            [Paragraph("&nbsp;&nbsp;&nbsp;&nbsp;e) com dispensa de emissão de documento fiscal", style_cell), Paragraph(fmt(s_sem), style_num)],
            [Paragraph("&nbsp;&nbsp;&nbsp;&nbsp;f) com emissão de documento fiscal", style_cell), Paragraph(fmt(s_com), style_num)],
            [Paragraph("<b>Total das receitas com prestação de serviços (e + f)</b>", style_cell_bold), Paragraph(fmt(s_tot), style_num)],

            # SEÇÃO IV - TOTAL GERAL
            [Paragraph("<b>IV - TOTAL GERAL DAS RECEITAS BRUTAS NO MÊS (I + II + III)</b>", style_cell_bold), Paragraph(fmt(total_geral), style_num)]
        ]

        t_quad = Table(table_rows, colWidths=[135 * mm, 45 * mm])
        t_quad.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
            ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#f1f5f9")),
            ("BACKGROUND", (0, 4), (-1, 4), colors.HexColor("#f8fafc")),
            ("BACKGROUND", (0, 5), (-1, 5), colors.HexColor("#f1f5f9")),
            ("BACKGROUND", (0, 8), (-1, 8), colors.HexColor("#f8fafc")),
            ("BACKGROUND", (0, 9), (-1, 9), colors.HexColor("#f1f5f9")),
            ("BACKGROUND", (0, 12), (-1, 12), colors.HexColor("#f8fafc")),
            ("BACKGROUND", (0, 13), (-1, 13), colors.HexColor("#e2e8f0")),
            ("PADDING", (0, 0), (-1, -1), 3),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(t_quad)
        story.append(Spacer(1, 6 * mm))

        # 4. Campo de Data e Assinatura Oficial do Titular
        dt_exibicao = data_emissao_str or "____ de _________________ de 2026"
        rodape_bloco = [
            Paragraph(f"<b>LOCAL E DATA:</b> {cidade}, {dt_exibicao}", style_cell),
            Spacer(1, 12 * mm),
            Paragraph("____________________________________________________________", ParagraphStyle("AssinLine", parent=style_cell, alignment=TA_CENTER)),
            Paragraph(f"<b>{razao_social}</b><br/><font size='7'>ASSINATURA DO EMPREENDEDOR INDIVIDUAL</font>", ParagraphStyle("AssinSub", parent=style_cell, alignment=TA_CENTER)),
            Spacer(1, 4 * mm),
            Paragraph("<b>Nota Legal CGSN:</b> É obrigatório anexar a este relatório os comprovantes das entradas de mercadorias e serviços tomados, bem como os documentos fiscais relativos às operações e prestações realizadas durante o mês de apuração. Este documento deve ser conservado em arquivo pelo prazo legal de 5 anos.", style_nota)
        ]
        story.append(KeepTogether(rodape_bloco))

        doc.build(story)
        pdf_bytes = buffer.getvalue()
        buffer.close()
        return pdf_bytes
