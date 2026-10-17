"""
Gerador de Parecer Técnico Executivo da Reforma Tributária (PDF).
Utiliza ReportLab com layout institucional, rigor técnico contábil e memória auditável completa.
"""
import io
from datetime import datetime
from typing import Dict, Any, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable, KeepTogether
)
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT, TA_JUSTIFY


class ReformaPdfGenerator:
    """Gera o documento formal em PDF do Parecer de Impacto da Reforma Tributária."""

    @classmethod
    def gerar_parecer_pdf(
        cls,
        razao_social: str,
        cnpj: str,
        regime_atual: str,
        cnae: Optional[str],
        versao_parecer: int,
        resultado_apuracao: Dict[str, Any],
        homologado_por: Optional[str] = None,
        homologado_em: Optional[datetime] = None
    ) -> io.BytesIO:
        """Monta o documento PDF completo em memória e retorna o buffer de bytes."""
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=14 * mm,
            rightMargin=14 * mm,
            topMargin=15 * mm,
            bottomMargin=15 * mm,
            title=f"Parecer Técnico Reforma Tributária - {razao_social}"
        )

        styles = getSampleStyleSheet()

        # Cores institucionais Janio Pontes SaaS
        cor_primaria = colors.HexColor("#1C3051")     # Navy
        cor_destaque = colors.HexColor("#312E81")     # Indigo Deep
        cor_suave = colors.HexColor("#F8FAFC")        # Fundo claro
        cor_borda = colors.HexColor("#CBD5E1")        # Cinza de borda
        cor_verde = colors.HexColor("#065F46")        # Emerald
        cor_alerta = colors.HexColor("#991B1B")       # Rose/Red

        # Estilos customizados
        estilo_titulo = ParagraphStyle(
            'TituloDoc',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=15,
            leading=18,
            textColor=cor_primaria,
            alignment=TA_LEFT
        )

        estilo_subtitulo = ParagraphStyle(
            'SubTituloDoc',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#475569"),
            alignment=TA_LEFT
        )

        estilo_secao = ParagraphStyle(
            'SecaoTitulo',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=11,
            leading=14,
            textColor=cor_destaque,
            spaceAfter=4
        )

        estilo_texto = ParagraphStyle(
            'TextoNormal',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=8.5,
            leading=11.5,
            textColor=colors.HexColor("#1E293B"),
            alignment=TA_JUSTIFY
        )

        estilo_tabela_th = ParagraphStyle(
            'TabelaTH',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=8,
            leading=10,
            textColor=colors.white,
            alignment=TA_CENTER
        )

        estilo_tabela_td = ParagraphStyle(
            'TabelaTD',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor("#1E293B"),
            alignment=TA_LEFT
        )

        estilo_tabela_td_dir = ParagraphStyle(
            'TabelaTDDir',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor("#1E293B"),
            alignment=TA_RIGHT
        )

        elements = []

        # 1. CABEÇALHO INSTITUCIONAL
        cabecalho_dados = [
            [
                Paragraph("<b>JANIO PONTES CONTABILIDADE & GESTÃO</b><br/><font size=7 color='#64748B'>DEPARTAMENTO DE CONSULTORIA E PLANEJAMENTO TRIBUTÁRIO</font>", estilo_subtitulo),
                Paragraph(f"<b>PARECER TÉCNICO Nº {versao_parecer:03d}/{datetime.now().year}</b><br/><font size=7 color='#64748B'>Data de Emissão: {datetime.now().strftime('%d/%m/%Y')}</font>", ParagraphStyle('CabDir', parent=estilo_subtitulo, alignment=TA_RIGHT))
            ]
        ]
        t_cab = Table(cabecalho_dados, colWidths=[110 * mm, 72 * mm])
        t_cab.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0)
        ]))
        elements.append(t_cab)
        elements.append(Spacer(1, 3 * mm))
        elements.append(HRFlowable(width="100%", thickness=1.5, color=cor_primaria, spaceAfter=8))

        # 2. TÍTULO DO PARECER
        elements.append(Paragraph("PARECER EXECUTIVO: IMPACTO DA REFORMA TRIBUTÁRIA (EC 132/2023)", estilo_titulo))
        elements.append(Paragraph("Avaliação Técnica Determinística, Transição 2026-2033 e Memória de Cálculo Auditável", estilo_subtitulo))
        elements.append(Spacer(1, 4 * mm))

        # 3. DADOS DO CONTRIBUINTE
        dados_cliente = [
            [
                Paragraph("<b>Razão Social:</b>", estilo_texto), Paragraph(razao_social, estilo_texto),
                Paragraph("<b>CNPJ:</b>", estilo_texto), Paragraph(cnpj or "Não informado", estilo_texto)
            ],
            [
                Paragraph("<b>Regime Vigente:</b>", estilo_texto), Paragraph(regime_atual, estilo_texto),
                Paragraph("<b>CNAE Principal:</b>", estilo_texto), Paragraph(cnae or "Geral", estilo_texto)
            ]
        ]
        t_cliente = Table(dados_cliente, colWidths=[25 * mm, 70 * mm, 25 * mm, 62 * mm])
        t_cliente.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), cor_suave),
            ('BOX', (0, 0), (-1, -1), 0.5, cor_borda),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3)
        ]))
        elements.append(t_cliente)
        elements.append(Spacer(1, 5 * mm))

        # 4. QUADRO RESUMO COMPARATIVO (ANTES x DEPOIS)
        elements.append(Paragraph("1. DIAGNÓSTICO COMPARATIVO DE IMPACTO TRIBUTÁRIO", estilo_secao))

        resumo = resultado_apuracao.get("resumo", {})
        tributo_atual = float(resumo.get("tributo_atual_anual", 0.0))
        tributo_futuro = float(resumo.get("tributo_futuro_anual", 0.0))
        delta_nominal = float(resumo.get("variacao_nominal_anual", 0.0))
        delta_perc = float(resumo.get("variacao_percentual_imposto", 0.0))

        cor_delta = cor_alerta if delta_nominal > 0 else cor_verde
        sinal_delta = "+" if delta_nominal > 0 else ""

        def format_br(val):
            return f"R$ {val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        dados_comparativo = [
            [
                Paragraph("Cenário", estilo_tabela_th),
                Paragraph("Faturamento Base", estilo_tabela_th),
                Paragraph("Tributação Anual", estilo_tabela_th),
                Paragraph("Alíquota Efetiva Líquida", estilo_tabela_th),
                Paragraph("Variação Anual", estilo_tabela_th)
            ],
            [
                Paragraph("<b>Situação Atual (Vigente)</b>", estilo_tabela_td),
                Paragraph(format_br(resumo.get("faturamento_anual", 0.0)), estilo_tabela_td_dir),
                Paragraph(format_br(tributo_atual), estilo_tabela_td_dir),
                Paragraph(f"{resumo.get('carga_atual_percentual', 0.0):.2f}%", estilo_tabela_td_dir),
                Paragraph("Marco Zero", estilo_tabela_td)
            ],
            [
                Paragraph("<b>Novo Sistema (2033 - Pleno)</b>", estilo_tabela_td),
                Paragraph(format_br(resumo.get("faturamento_anual", 0.0)), estilo_tabela_td_dir),
                Paragraph(format_br(tributo_futuro), estilo_tabela_td_dir),
                Paragraph(f"{resumo.get('carga_futura_percentual', 0.0):.2f}%", estilo_tabela_td_dir),
                Paragraph(f"<b><font color='{cor_delta.hexval()}'>{sinal_delta}{format_br(delta_nominal)} ({sinal_delta}{delta_perc:.2f}%)</font></b>", estilo_tabela_td_dir)
            ]
        ]
        t_comp = Table(dados_comparativo, colWidths=[45 * mm, 32 * mm, 35 * mm, 35 * mm, 35 * mm])
        t_comp.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), cor_primaria),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.5, cor_borda),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, cor_suave]),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4)
        ]))
        elements.append(t_comp)
        elements.append(Spacer(1, 4 * mm))

        # 5. ANÁLISE DE SENSIBILIDADE A CRÉDITOS & BREAK-EVEN
        elements.append(Paragraph("2. ANÁLISE DE CRÉDITOS OPERACIONAIS & FOLHA DE PAGAMENTO", estilo_secao))
        indicadores = resultado_apuracao.get("indicadores_credito", {})
        termometro = indicadores.get("termometro_folha", {})
        breakeven = indicadores.get("ponto_equilibrio", {})

        diagnostico_credito = termometro.get("diagnostico", "Análise de sensibilidade concluída.")
        texto_credito = f"""
        <b>Classificação de Risco Operacional:</b> {termometro.get('classificacao_risco', 'NEUTRO')}.<br/>
        {diagnostico_credito}<br/>
        <b>Ponto de Equilíbrio (Break-Even):</b> Para neutralizar a variação de carga no novo modelo tributário, a entidade necessita comprovar aquisições anuais de insumos sujeitas a crédito amplo no montante mínimo de <b>{format_br(breakeven.get('compras_necessarias_break_even', 0.0))}</b> ({breakeven.get('percentual_compras_sobre_receita', 0.0):.2f}% da receita bruta).
        """
        elements.append(Paragraph(texto_credito, estilo_texto))
        elements.append(Spacer(1, 4 * mm))

        # 6. CRONOGRAMA DA CURVA DE TRANSIÇÃO (2026 - 2033)
        elements.append(Paragraph("3. CRONOGRAMA DA CURVA DE TRANSIÇÃO PROGRESSIVA (ADCT - EC 132/2023)", estilo_secao))
        cronograma = resultado_apuracao.get("cronograma_transicao", [])

        linhas_transicao = [
            [
                Paragraph("Ano", estilo_tabela_th),
                Paragraph("Marco Legal Constitucional", estilo_tabela_th),
                Paragraph("CBS (%)", estilo_tabela_th),
                Paragraph("IBS (%)", estilo_tabela_th),
                Paragraph("Extinção Antiga", estilo_tabela_th),
                Paragraph("Custo Anual Estimado", estilo_tabela_th)
            ]
        ]
        for item in cronograma:
            linhas_transicao.append([
                Paragraph(str(item.get("ano")), estilo_tabela_td),
                Paragraph(item.get("descricao", ""), estilo_tabela_td),
                Paragraph(f"{item.get('aliquota_cbs_percentual', 0.0):.2f}%", estilo_tabela_td_dir),
                Paragraph(f"{item.get('aliquota_ibs_percentual', 0.0):.2f}%", estilo_tabela_td_dir),
                Paragraph(f"{item.get('percentual_extincao_tributos_antigos', 0.0):.1f}%", estilo_tabela_td_dir),
                Paragraph(format_br(item.get("valor_estimado_tributo", 0.0)), estilo_tabela_td_dir)
            ])

        t_trans = Table(linhas_transicao, colWidths=[15 * mm, 62 * mm, 23 * mm, 23 * mm, 27 * mm, 32 * mm])
        t_trans.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), cor_destaque),
            ('GRID', (0, 0), (-1, -1), 0.5, cor_borda),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, cor_suave]),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3)
        ]))
        elements.append(t_trans)
        elements.append(Spacer(1, 5 * mm))

        # 7. MEMORIAL DE CÁLCULO AUDITÁVEL (7 PASSOS)
        elements.append(KeepTogether([
            Paragraph("4. MEMORIAL DE CÁLCULO DETERMINÍSTICO (AUDITORIA PASSO A PASSO)", estilo_secao),
            Paragraph("Demonstrativo do cálculo passo a passo fundamentado nos dispositivos legais pertinentes:", estilo_subtitulo),
            Spacer(1, 2 * mm)
        ]))

        memoria = resultado_apuracao.get("memoria_calculo", [])
        for p in memoria:
            bloco_passo = [
                [
                    Paragraph(f"<b>Passo {p.get('passo')}: {p.get('titulo')}</b>", estilo_texto),
                    Paragraph(f"<font color='#6366F1'>{p.get('fundamento_legal')}</font>", ParagraphStyle('PFund', parent=estilo_tabela_td_dir))
                ],
                [
                    Paragraph(f"<b>Fórmula:</b> {p.get('formula')}<br/><b>Memória:</b> {p.get('memoria_calculo')}", estilo_tabela_td),
                    Paragraph(f"<b>Subtotal:</b> {p.get('subtotal')}", estilo_tabela_td_dir)
                ]
            ]
            t_passo = Table(bloco_passo, colWidths=[130 * mm, 52 * mm])
            t_passo.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#EEF2F6")),
                ('BOX', (0, 0), (-1, -1), 0.5, cor_borda),
                ('TOPPADDING', (0, 0), (-1, -1), 2.5),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5)
            ]))
            elements.append(KeepTogether([t_passo, Spacer(1, 2 * mm)]))

        # 8. TERMO DE RESPONSABILIDADE E HOMOLOGAÇÃO TÉCNICA
        elements.append(Spacer(1, 4 * mm))
        homologa_texto = "Parecer em elaboração técnica (Rascunho de Planejamento)."
        if homologado_por:
            data_h_str = homologado_em.strftime('%d/%m/%Y às %H:%M') if homologado_em else datetime.now().strftime('%d/%m/%Y')
            homologa_texto = f"Homologado e certificado tecnicamente por <b>{homologado_por}</b> em {data_h_str}."

        dados_assinatura = [
            [
                Paragraph(f"<b>Janio Pontes Contabilidade & Consultoria Tributária</b><br/>{homologa_texto}", estilo_texto),
                Paragraph("__________________________________________<br/><b>Responsável Técnico / CRC</b>", ParagraphStyle('Assina', parent=estilo_texto, alignment=TA_CENTER))
            ]
        ]
        t_assina = Table(dados_assinatura, colWidths=[105 * mm, 77 * mm])
        t_assina.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
            ('TOPPADDING', (0, 0), (-1, -1), 8)
        ]))
        elements.append(KeepTogether([t_assina]))

        # Compilar documento
        doc.build(elements)
        buffer.seek(0)
        return buffer
