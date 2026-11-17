"""
Gerador de Parecer Técnico Executivo da Reforma Tributária (PDF).
Utiliza ReportLab com layout institucional, rigor técnico contábil e memória auditável completa.
"""
import io
from datetime import datetime
from typing import Dict, Any, Optional

from app.core.timezone import agora_br, para_brasilia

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
        homologado_em: Optional[datetime] = None,
        setor: Optional[str] = None,
        periodo_referencia: Optional[str] = None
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

        agora = agora_br()
        # 1. CABEÇALHO INSTITUCIONAL
        cabecalho_dados = [
            [
                Paragraph("<b>JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</b><br/><font size=7 color='#64748B'>NCE - NÚCLEO DE CONSULTORIA ESTRATÉGICA</font>", estilo_subtitulo),
                Paragraph(f"<b>PARECER TÉCNICO Nº {versao_parecer:03d}/{agora.year}</b><br/><font size=7 color='#64748B'>Data de Emissão: {agora.strftime('%d/%m/%Y')}</font>", ParagraphStyle('CabDir', parent=estilo_subtitulo, alignment=TA_RIGHT))
            ]
        ]
        t_cab = Table(cabecalho_dados, colWidths=[122 * mm, 60 * mm])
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

        periodo_ref = (
            periodo_referencia
            or resultado_apuracao.get("periodo_referencia")
            or resultado_apuracao.get("competencia_base")
            or resultado_apuracao.get("resumo", {}).get("periodo_referencia")
            or resultado_apuracao.get("resumo", {}).get("competencia_base")
            or "12 Meses Acumulados"
        )

        is_simples_regime = "SIMPLES" in regime_atual.upper() or resumo.get("is_simples", False)

        if is_simples_regime:
            das_global = float(resumo.get("das_total_vigente") or tributo_atual)
            fat_anual = float(resumo.get("faturamento_anual", 0.0)) or 1.0
            consumo_vigente = float(resumo.get("tributos_consumo_vigente") or (das_global * 0.5355))
            renda_cpp_vigente = float(resumo.get("tributos_renda_cpp_vigente") or (das_global - consumo_vigente))
            aliq_global = (das_global / fat_anual) * 100.0

            custo_misto_total = float(resumo.get("custo_futuro_simples_misto") or (tributo_futuro + renda_cpp_vigente))
            aliq_misto_total = (custo_misto_total / fat_anual) * 100.0
            delta_misto_nominal = custo_misto_total - das_global
            delta_misto_perc = (delta_misto_nominal / das_global * 100.0) if das_global > 0 else 0.0

            cor_delta_misto = cor_alerta if delta_misto_nominal > 0 else cor_verde
            sinal_misto = "+" if delta_misto_nominal > 0 else ""

            dados_comparativo = [
                [
                    Paragraph("Cenário", estilo_tabela_th),
                    Paragraph(f"Faturamento Base<br/><font size=6 color='#CBD5E1'>Ref: {periodo_ref}</font>", estilo_tabela_th),
                    Paragraph("Custo Tributário Anual<br/><font size=6 color='#CBD5E1'>(Composição do Recolhimento)</font>", estilo_tabela_th),
                    Paragraph("Alíquota Efetiva Global", estilo_tabela_th),
                    Paragraph("Variação Anual vs Vigente", estilo_tabela_th)
                ],
                [
                    Paragraph("<b>Situação Atual (Vigente)</b><br/><font size=6 color='#64748B'>Guia Única DAS (Balancete/PGDAS)</font>", estilo_tabela_td),
                    Paragraph(format_br(fat_anual), estilo_tabela_td_dir),
                    Paragraph(f"<b>{format_br(das_global)}</b><br/><font size=6 color='#64748B'>Consumo: {format_br(consumo_vigente)} | Renda/CPP: {format_br(renda_cpp_vigente)}</font>", estilo_tabela_td_dir),
                    Paragraph(f"<b>{aliq_global:.2f}%</b>", estilo_tabela_td_dir),
                    Paragraph("Marco Zero", estilo_tabela_td)
                ],
                [
                    Paragraph("<b>Cenário A: Simples Tradicional</b><br/><font size=6 color='#059669'>Regime Unificado Preservado (Art. 146 CF)</font>", estilo_tabela_td),
                    Paragraph(format_br(fat_anual), estilo_tabela_td_dir),
                    Paragraph(f"<b>{format_br(das_global)}</b><br/><font size=6 color='#059669'>Recolhimento 100% no DAS Unificado</font>", estilo_tabela_td_dir),
                    Paragraph(f"<b>{aliq_global:.2f}%</b>", estilo_tabela_td_dir),
                    Paragraph("<font color='#059669'><b>R$ 0,00 (0,0%) [Estável]</b></font>", estilo_tabela_td_dir)
                ],
                [
                    Paragraph("<b>Cenário B: Simples Misto / Híbrido</b><br/><font size=6 color='#64748B'>IBS/CBS por fora + DAS Renda/CPP</font>", estilo_tabela_td),
                    Paragraph(format_br(fat_anual), estilo_tabela_td_dir),
                    Paragraph(f"<b>{format_br(custo_misto_total)}</b><br/><font size=6 color='#64748B'>IBS/CBS: {format_br(tributo_futuro)} + DAS: {format_br(renda_cpp_vigente)}</font>", estilo_tabela_td_dir),
                    Paragraph(f"<b>{aliq_misto_total:.2f}%</b>", estilo_tabela_td_dir),
                    Paragraph(f"<b><font color='{cor_delta_misto.hexval()}'>{sinal_misto}{format_br(delta_misto_nominal)} ({sinal_misto}{delta_misto_perc:.1f}%)</font></b>", estilo_tabela_td_dir)
                ]
            ]
            t_comp = Table(dados_comparativo, colWidths=[48 * mm, 30 * mm, 40 * mm, 30 * mm, 34 * mm])
            t_comp.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), cor_primaria),
                ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                ('GRID', (0, 0), (-1, -1), 0.5, cor_borda),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, cor_suave]),
                ('TOPPADDING', (0, 0), (-1, -1), 2.5),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5)
            ]))
            elements.append(t_comp)
            elements.append(Spacer(1, 1 * mm))
            nota_escopo = (
                f"<font size=6.2 color='#64748B'>* <b>Auditoria Contábil ({periodo_ref}):</b> O balancete analítico apura recolhimento anual real de <b>{format_br(das_global)}</b> ({aliq_global:.2f}% da receita), "
                f"composto tecnicamente por tributos sobre o consumo (PIS, COFINS e ISS substituídos na reforma por IBS/CBS) e tributos sobre renda e previdência (IRPJ, CSLL e CPP patronal). "
                f"A EC 132/2023 garante a opção de manter o Simples Tradicional sem aumento compulsório em 2033.</font>"
            )
            elements.append(Paragraph(nota_escopo, estilo_texto))
            elements.append(Spacer(1, 2.5 * mm))
        else:
            dados_comparativo = [
                [
                    Paragraph("Cenário", estilo_tabela_th),
                    Paragraph(f"Faturamento Base<br/><font size=6 color='#CBD5E1'>Ref: {periodo_ref}</font>", estilo_tabela_th),
                    Paragraph("Tributação Anual<br/><font size=6 color='#CBD5E1'>(Consumo/Receita)*</font>", estilo_tabela_th),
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
                ('TOPPADDING', (0, 0), (-1, -1), 3),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 3)
            ]))
            elements.append(t_comp)
            elements.append(Spacer(1, 1 * mm))
            nota_escopo = f"<font size=6.5 color='#64748B'>* <b>Período Contábil Auditado:</b> {periodo_ref} (12 meses acumulados). <b>Nota de Escopo Legal:</b> Avaliação exclusiva dos tributos sobre o consumo (PIS, COFINS, ISS e ICMS substituídos por IBS e CBS). IRPJ e CSLL sobre o lucro contábil continuam regidos pelas normas vigentes.</font>"
            elements.append(Paragraph(nota_escopo, estilo_texto))
            elements.append(Spacer(1, 3 * mm))

        # 5. ANÁLISE DE SENSIBILIDADE A CRÉDITOS & BREAK-EVEN
        elements.append(Paragraph("2. ANÁLISE DE CRÉDITOS OPERACIONAIS & FOLHA DE PAGAMENTO", estilo_secao))
        indicadores = resultado_apuracao.get("indicadores_credito", {})
        termometro = indicadores.get("termometro_folha", {})
        breakeven = indicadores.get("ponto_equilibrio", {})
        auditoria_forn = indicadores.get("auditoria_fornecedores", {})

        diagnostico_credito = termometro.get("diagnostico", "Análise de sensibilidade concluída.")

        # Tabela de Decomposição do Perfil de Créditos dos Custos Operacionais
        custo_total_op = termometro.get("custo_total_operacional", 0.0) or 1.0
        dados_mix_custos = [
            [
                Paragraph("Componente Operacional", estilo_tabela_th),
                Paragraph("Classificação de Crédito IBS/CBS", estilo_tabela_th),
                Paragraph("Valor Anual (R$)", estilo_tabela_th),
                Paragraph("% s/ Custo Total", estilo_tabela_th)
            ],
            [
                Paragraph("Insumos/Serviços - Regime Normal", estilo_tabela_td),
                Paragraph("<font color='#059669'><b>Crédito Pleno (26,50%)</b></font>", estilo_tabela_td),
                Paragraph(format_br(termometro.get("insumos_normal_valor", 0.0)), estilo_tabela_td_dir),
                Paragraph(f"{termometro.get('proporcao_credito_pleno_pct', 0.0):.2f}%", estilo_tabela_td_dir)
            ],
            [
                Paragraph("Aquisições de Fornecedores Simples Nacional", estilo_tabela_td),
                Paragraph(f"<font color='#D97706'>Crédito Restrito (DAS {auditoria_forn.get('aliquota_media_credito_simples', 4.50):.1f}%)</font>", estilo_tabela_td),
                Paragraph(format_br(termometro.get("insumos_simples_valor", 0.0)), estilo_tabela_td_dir),
                Paragraph(f"{(termometro.get('insumos_simples_valor', 0.0) / custo_total_op * 100):.2f}%", estilo_tabela_td_dir)
            ],
            [
                Paragraph("Serviços Terceirizados MEI / Sem Crédito", estilo_tabela_td),
                Paragraph("<font color='#DC2626'>Sem Direito a Crédito (0%)</font>", estilo_tabela_td),
                Paragraph(format_br(termometro.get("insumos_mei_valor", 0.0)), estilo_tabela_td_dir),
                Paragraph(f"{(termometro.get('insumos_mei_valor', 0.0) / custo_total_op * 100):.2f}%", estilo_tabela_td_dir)
            ],
            [
                Paragraph("Folha de Pessoal CLT e Pró-labore", estilo_tabela_td),
                Paragraph("<font color='#DC2626'>Vedação Legal (EC 132/23 - 0%)</font>", estilo_tabela_td),
                Paragraph(format_br(termometro.get("folha_valor", 0.0)), estilo_tabela_td_dir),
                Paragraph(f"{termometro.get('proporcao_folha_pct', 0.0):.2f}%", estilo_tabela_td_dir)
            ],
            [
                Paragraph("<b>Total de Custos Operacionais Apurados</b>", estilo_tabela_td),
                Paragraph(f"<b>Sem Crédito Pleno: {termometro.get('proporcao_sem_credito_pct', 0.0):.2f}%</b>", estilo_tabela_td),
                Paragraph(f"<b>{format_br(termometro.get('custo_total_operacional', 0.0))}</b>", estilo_tabela_td_dir),
                Paragraph("<b>100,00%</b>", estilo_tabela_td_dir)
            ]
        ]
        t_mix = Table(dados_mix_custos, colWidths=[65 * mm, 50 * mm, 35 * mm, 32 * mm])
        t_mix.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), cor_destaque),
            ('GRID', (0, 0), (-1, -1), 0.5, cor_borda),
            ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, cor_suave]),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor("#EEF2F6")),
            ('TOPPADDING', (0, 0), (-1, -1), 2.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5)
        ]))
        elements.append(t_mix)
        elements.append(Spacer(1, 3 * mm))

        cor_risco_map = {"ALTO_RISCO": "#DC2626", "MEDIO_RISCO": "#D97706", "BAIXO_RISCO": "#059669"}
        cor_risco_hex = cor_risco_map.get(termometro.get('classificacao_risco'), "#475569")

        status_be = breakeven.get("status_equilibrio")
        if not status_be:
            status_be = "SUPERAVIT" if breakeven.get("delta_imposto", 0.0) <= 0 else "DEFICIT"

        compras_nec = breakeven.get("compras_necessarias_break_even", 0.0)
        pct_nec = breakeven.get("percentual_compras_sobre_receita", 0.0)
        cred_nec = breakeven.get("creditos_necessarios_break_even", 0.0)

        compras_reais = breakeven.get("compras_reais_apuradas", 0.0)
        if not compras_reais or compras_reais <= 0:
            compras_reais = (termometro.get("custo_total_operacional", 0.0) - termometro.get("folha_valor", 0.0))

        cred_reais = breakeven.get("creditos_reais_apurados", 0.0)
        if not cred_reais or cred_reais <= 0:
            cred_reais = auditoria_forn.get("credito_real_apurado", 0.0)

        razao_cob = breakeven.get("razao_cobertura_pct")
        if razao_cob is None:
            razao_cob = (cred_reais / cred_nec * 100.0) if cred_nec > 0 else 100.0

        margem_seg = breakeven.get("margem_seguranca_pct")
        if margem_seg is None:
            margem_seg = razao_cob - 100.0

        if status_be == "SUPERAVIT":
            bloco_be = (
                f"<b>Ponto de Equilíbrio Fiscal (Break-Even):</b> Para não haver aumento de impostos em relação ao atual, o piso anual de compras com crédito seria de <b>{format_br(compras_nec)}</b> ({pct_nec:.2f}% da receita bruta), gerando {format_br(cred_nec)} em créditos tributários.<br/>"
                f"<b>Posição Real da Empresa:</b> <font color='#059669'><b>Zona de Conforto (Superávit de Créditos)</b></font>. A entidade apura <b>{format_br(compras_reais)}</b> em insumos e serviços ({format_br(cred_reais)} em créditos), cobrindo <b>{razao_cob:.1f}%</b> do piso de equilíbrio (+{margem_seg:.1f}% de margem de segurança). Esse excedente de créditos sustenta a expressiva economia tributária obtida."
            )
        else:
            reajuste_nec = breakeven.get("reajuste_preco_necessario_pct", 0.0)
            bloco_be = (
                f"<b>Ponto de Equilíbrio Fiscal (Break-Even):</b> Para neutralizar a variação de carga tributária, o piso anual de compras com crédito seria de <b>{format_br(compras_nec)}</b> ({pct_nec:.2f}% da receita bruta), gerando {format_br(cred_nec)} em créditos tributários.<br/>"
                f"<b>Posição Real da Empresa:</b> <font color='#DC2626'><b>Abaixo do Ponto de Equilíbrio (Déficit de Créditos)</b></font>. As compras com crédito ({format_br(compras_reais)}) cobrem <b>{razao_cob:.1f}%</b> do piso necessário. Recomenda-se priorizar compras no Regime Normal ou aplicar reajuste de preços de <b>{reajuste_nec:.2f}%</b> para preservar a margem líquida."
            )

        risco_bruto = termometro.get('classificacao_risco', 'NEUTRO')
        if delta_nominal < 0 and risco_bruto in ["MEDIO_RISCO", "ALTO_RISCO"]:
            rotulo_risco = "RISCO OPERACIONAL MITIGADO (BLINDAGEM SETORIAL)"
            cor_risco_hex = "#059669"
            sub_diagnostico = f"Embora {termometro.get('proporcao_sem_credito_pct', 0.0):.2f}% dos custos não gerem crédito pleno (folha CLT e prestadores), a alíquota reduzida de saída combinada aos créditos plenos de 26,50% sobre os insumos elimina qualquer risco de compressão de margem."
        else:
            rotulo_risco = risco_bruto
            sub_diagnostico = diagnostico_credito

        texto_credito = f"""
        <b>Classificação de Sensibilidade Operacional:</b> <font color='{cor_risco_hex}'><b>{rotulo_risco}</b></font>.<br/>
        {sub_diagnostico}<br/>
        {bloco_be}
        """
        elements.append(Paragraph(texto_credito, estilo_texto))
        elements.append(Spacer(1, 3.5 * mm))

        num_secao = 3
        # SEÇÃO B2B & SIMPLES NACIONAL (SE HOUVER DECISAO_SIMPLES OU B2B)
        decisao_simples = resultado_apuracao.get("decisao_simples")
        if decisao_simples:
            bloco_secao_simples = []
            bloco_secao_simples.append(Paragraph(f"{num_secao}. ANÁLISE DE IMPACTO COMERCIAL B2B & ARBITRAGEM DO SIMPLES NACIONAL", estilo_secao))
            num_secao += 1

            cen_trad = decisao_simples.get("cenario_tradicional", {})
            cen_misto = decisao_simples.get("cenario_misto", {})

            texto_b2b_explicacao = """
            <b>Demanda por Créditos da Carteira B2B:</b> Na sistemática da Reforma Tributária (EC 132/2023), clientes pessoas jurídicas tributados pelo Regime Normal (Lucro Real ou Lucro Presumido) demandam créditos plenos de IBS/CBS para abater de suas operações. 
            Ao contratar empresas no <b>Simples Nacional Puro/Tradicional</b>, o tomador aproveita apenas o crédito restrito da guia DAS (apenas ~3% a 5%), arcando com uma perda de créditos superior a 20 pontos percentuais. 
            <b>Quanto maior a participação de clientes B2B na carteira da empresa, mais intensa e consistente será a cobrança comercial</b> por concessão de descontos compensatórios ou ameaça de substituição por fornecedores que transfiram créditos integrais.
            """
            bloco_secao_simples.append(Paragraph(texto_b2b_explicacao, estilo_texto))
            bloco_secao_simples.append(Spacer(1, 2 * mm))

            origem_b2b = resultado_apuracao.get("origem_b2b") or "ESTIMADO_SEM_A10"
            pct_b2b_val = float(decisao_simples.get("percentual_b2b", 50.0) or 50.0)
            pct_b2c_val = round(100.0 - pct_b2b_val, 2)

            if origem_b2b == "DOMINIO_SERVICOS_AUDITADO":
                bloco_auditoria_a10 = f"""
                <font color='#059669'><b>✓ CERTIFICAÇÃO DE AUDITORIA DE CLIENTES (DOMÍNIO SISTEMAS - SERVIÇOS PRESTADOS):</b></font><br/>
                O percentual de adquirentes corporativos (<b>{pct_b2b_val:.1f}% B2B</b> vs <b>{pct_b2c_val:.1f}% B2C</b>) foi <b>apurado e certificado com exatidão matemática</b> com base no relatório analítico de Serviços Prestados do sistema <b>Domínio</b> anexado ao dossiê, discriminando nota por nota os tomadores pessoa jurídica (CNPJ) e pessoa física (CPF). A base de clientes aptos a créditos de IBS/CBS está 100% auditada documentalmente.
                """
                bg_box = colors.HexColor("#ECFDF5")
                border_box = colors.HexColor("#059669")
            elif origem_b2b == "A10_AUDITADO":
                bloco_auditoria_a10 = f"""
                <font color='#059669'><b>✓ CERTIFICAÇÃO DE AUDITORIA DE CLIENTES (SISTEMA A10):</b></font><br/>
                O percentual de adquirentes corporativos (<b>{pct_b2b_val:.1f}% B2B</b> vs <b>{pct_b2c_val:.1f}% B2C</b>) foi <b>apurado e certificado com exatidão</b> com base no relatório analítico de faturamento do sistema <b>A10</b> anexado ao dossiê. A base de clientes interessados em créditos de IBS/CBS está 100% auditada documentalmente.
                """
                bg_box = colors.HexColor("#ECFDF5")
                border_box = colors.HexColor("#059669")
            else:
                bloco_auditoria_a10 = f"""
                <font color='#D97706'><b>⚠ RESSALVA DE AUDITORIA: RELATÓRIO ANALÍTICO DE CLIENTES NÃO ANEXADO:</b></font><br/>
                O percentual de clientes corporativos (B2B: <b>{pct_b2b_val:.1f}%</b>) adotado neste parecer baseia-se em <b>estimativa preliminar declarada</b>, pois não foi anexado relatório analítico de destinatários (Sistema A10 ou Domínio Serviços Prestados com CNPJ vs CPF).<br/>
                <b>Nota Técnica aos Sócios:</b> Somente com o relatório analítico de notas fiscais é possível comprovar com certeza matemática o percentual real de clientes interessados em créditos na Reforma Tributária. Recomenda-se o upload do relatório de Serviços do Domínio ou Vendas do A10 para cálculo exato e definitivo antes de qualquer opção formal por Simples Misto ou migração de regime.
                """
                bg_box = colors.HexColor("#FFFBEB")
                border_box = colors.HexColor("#D97706")

            t_box_a10 = Table([[Paragraph(bloco_auditoria_a10, estilo_texto)]], colWidths=[182 * mm])
            t_box_a10.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), bg_box),
                ('BOX', (0, 0), (-1, -1), 0.75, border_box),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                ('LEFTPADDING', (0, 0), (-1, -1), 6),
                ('RIGHTPADDING', (0, 0), (-1, -1), 6)
            ]))
            bloco_secao_simples.append(t_box_a10)
            bloco_secao_simples.append(Spacer(1, 3 * mm))

            aliq_cred_misto = decisao_simples.get("aliquota_credito_transferido_misto") or resultado_apuracao.get("detalhamento_futuro", {}).get("aliquota_efetiva", 26.50)
            aliq_cred_texto = f"{aliq_cred_misto:.2f}%".replace(".00%", "%")

            dados_simples = [
                [
                    Paragraph("Modelo de Enquadramento", estilo_tabela_th),
                    Paragraph("Crédito Transferido ao Cliente", estilo_tabela_th),
                    Paragraph("Custo Tributário Direto", estilo_tabela_th),
                    Paragraph("Risco Comercial B2B", estilo_tabela_th),
                    Paragraph("Custo Efetivo Ponderado", estilo_tabela_th)
                ],
                [
                    Paragraph("<b>Simples Tradicional</b><br/><font size=6.5 color='#64748B'>Tudo unificado no DAS</font>", estilo_tabela_td),
                    Paragraph("<font color='#DC2626'>Restrito (~3% a 5%)</font>", estilo_tabela_td),
                    Paragraph(format_br(cen_trad.get("custo_tributario_direto") or cen_trad.get("custo_tributario_total", 0.0)), estilo_tabela_td_dir),
                    Paragraph(format_br(cen_trad.get("risco_comercial_b2b", 0.0)), estilo_tabela_td_dir),
                    Paragraph(f"<b>{format_br(cen_trad.get('custo_efetivo_ponderado', 0.0))}</b>", estilo_tabela_td_dir)
                ],
                [
                    Paragraph("<b>Simples Misto / Híbrido</b><br/><font size=6.5 color='#64748B'>IBS/CBS por fora (Art. 146 CF)</font>", estilo_tabela_td),
                    Paragraph(f"<font color='#059669'><b>Integral da Op. ({aliq_cred_texto})</b></font>", estilo_tabela_td),
                    Paragraph(format_br(cen_misto.get("custo_tributario_direto") or cen_misto.get("custo_total_misto", 0.0)), estilo_tabela_td_dir),
                    Paragraph("R$ 0,00 (Protegido)", estilo_tabela_td_dir),
                    Paragraph(f"<b>{format_br(cen_misto.get('custo_efetivo_ponderado', cen_misto.get('custo_total_misto', 0.0)))}</b>", estilo_tabela_td_dir)
                ]
            ]
            t_simples = Table(dados_simples, colWidths=[52 * mm, 38 * mm, 32 * mm, 30 * mm, 30 * mm])
            t_simples.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), cor_primaria),
                ('GRID', (0, 0), (-1, -1), 0.5, cor_borda),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, cor_suave]),
                ('TOPPADDING', (0, 0), (-1, -1), 3),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 3)
            ]))
            bloco_secao_simples.append(t_simples)
            bloco_secao_simples.append(Spacer(1, 2.5 * mm))

            rec_cor = "#059669" if decisao_simples.get("opcao_recomendada") == "MISTO" else "#1E293B"
            texto_veredito = f"<b>Recomendação Estratégica:</b> <font color='{rec_cor}'><b>{decisao_simples.get('resumo_executivo', '')}</b></font>"
            bloco_secao_simples.append(Paragraph(texto_veredito, estilo_texto))
            bloco_secao_simples.append(Spacer(1, 4 * mm))

            elements.append(KeepTogether(bloco_secao_simples))

        # CRONOGRAMA DA CURVA DE TRANSIÇÃO (2026 - 2033)
        elements.append(Paragraph(f"{num_secao}. CRONOGRAMA DA CURVA DE TRANSIÇÃO PROGRESSIVA (ADCT - EC 132/2023)", estilo_secao))
        num_secao += 1
        cronograma = resultado_apuracao.get("cronograma_transicao", [])

        linhas_transicao = [
            [
                Paragraph("Ano", estilo_tabela_th),
                Paragraph("Marco Legal Constitucional", estilo_tabela_th),
                Paragraph("CBS (%)", estilo_tabela_th),
                Paragraph("IBS (%)", estilo_tabela_th),
                Paragraph("Fase de Extinção<br/><font size=6 color='#CBD5E1'>Tributos Antigos</font>", estilo_tabela_th),
                Paragraph("Custo Anual Estimado", estilo_tabela_th),
                Paragraph("Impacto Anual<br/>(Ganho/Perda)", estilo_tabela_th)
            ]
        ]
        for item in cronograma:
            valor_estimado = float(item.get("valor_estimado_tributo") or item.get("total_recolher") or 0.0)
            delta = item.get("delta_nominal")
            if delta is None:
                delta = valor_estimado - tributo_atual
            else:
                delta = float(delta)

            var_pct = item.get("variacao_percentual")
            if var_pct is None:
                var_pct = (delta / tributo_atual * 100.0) if tributo_atual > 0 else 0.0
            else:
                var_pct = float(var_pct)

            if abs(delta) < 0.01:
                txt_impacto = "<font color='#64748B'><b>R$ 0,00</b><br/><font size=6.5>(0,0%)</font></font>"
            elif delta < 0:
                str_pct = f"{abs(var_pct):.1f}%".replace(".", ",")
                txt_impacto = f"<font color='#047857'><b>- {format_br(abs(delta))}</b><br/><font size=6.5>(-{str_pct})</font></font>"
            else:
                str_pct = f"{abs(var_pct):.1f}%".replace(".", ",")
                txt_impacto = f"<font color='#991B1B'><b>+ {format_br(abs(delta))}</b><br/><font size=6.5>(+{str_pct})</font></font>"

            ano_val = int(item.get("ano", 0))
            if ano_val == 2026:
                txt_extincao = "0,0%"
            elif ano_val in [2027, 2028]:
                txt_extincao = "<b>100% PIS/COF</b><br/><font size=6 color='#64748B'>ICMS/ISS 0%</font>"
            elif 2029 <= ano_val <= 2032:
                pct_ext = item.get('percentual_extincao_tributos_antigos', 0.0)
                txt_extincao = f"<b>{pct_ext:.0f}% ICMS/ISS</b><br/><font size=6 color='#64748B'>PIS/COF 100%</font>"
            elif ano_val >= 2033:
                txt_extincao = "<b>100% Extinto</b><br/><font size=6 color='#059669'>IBS/CBS Pleno</font>"
            else:
                txt_extincao = f"{item.get('percentual_extincao_tributos_antigos', 0.0):.1f}%"

            linhas_transicao.append([
                Paragraph(str(item.get("ano")), estilo_tabela_td),
                Paragraph(item.get("descricao", ""), estilo_tabela_td),
                Paragraph(f"{item.get('aliquota_cbs_percentual', 0.0):.2f}%", estilo_tabela_td_dir),
                Paragraph(f"{item.get('aliquota_ibs_percentual', 0.0):.2f}%", estilo_tabela_td_dir),
                Paragraph(txt_extincao, estilo_tabela_td_dir),
                Paragraph(format_br(valor_estimado), estilo_tabela_td_dir),
                Paragraph(txt_impacto, estilo_tabela_td_dir)
            ])

        t_trans = Table(linhas_transicao, colWidths=[13 * mm, 47 * mm, 17 * mm, 17 * mm, 25 * mm, 28 * mm, 35 * mm])
        t_trans.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), cor_destaque),
            ('GRID', (0, 0), (-1, -1), 0.5, cor_borda),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, cor_suave]),
            ('TOPPADDING', (0, 0), (-1, -1), 2.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE')
        ]))
        elements.append(t_trans)
        nota_trans = "<font size=6.2 color='#64748B'>* <b>Nota Técnica (ADCT arts. 129 e 130):</b> De 2029 a 2032 o ICMS/ISS reduzem-se em 10% a.a. com introdução proporcional do IBS (10% a 40%). Em 2033 extinguem-se os 60% restantes dos tributos antigos com vigência de 100% do IBS pleno.</font>"
        elements.append(Paragraph(nota_trans, estilo_texto))
        elements.append(Spacer(1, 3 * mm))

        # 7. MEMORIAL DE CÁLCULO AUDITÁVEL (7 PASSOS)
        elements.append(KeepTogether([
            Paragraph(f"{num_secao}. MEMORIAL DE CÁLCULO DETERMINÍSTICO (AUDITORIA PASSO A PASSO)", estilo_secao),
            Paragraph("Demonstrativo do cálculo passo a passo fundamentado nos dispositivos legais pertinentes:", estilo_subtitulo),
            Spacer(1, 2 * mm)
        ]))

        memoria = resultado_apuracao.get("memoria_calculo", [])
        for p in memoria:
            bloco_passo = [
                [Paragraph(f"<b>Passo {p.get('passo')}: {p.get('titulo')}</b>", estilo_texto), Paragraph(f"<font color='#6366F1'>{p.get('fundamento_legal')}</font>", ParagraphStyle('PFund', parent=estilo_tabela_td_dir))],
                [Paragraph(f"<b>Fórmula:</b> {p.get('formula')}<br/><b>Memória:</b> {p.get('memoria_calculo')}", estilo_tabela_td), Paragraph(f"<b>Subtotal:</b> {p.get('subtotal')}", estilo_tabela_td_dir)]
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
        if homologado_por:
            dt_h = para_brasilia(homologado_em) if homologado_em else agora_br()
            data_h_str = dt_h.strftime('%d/%m/%Y às %H:%M')
            homologa_texto = f"Homologado e certificado tecnicamente por <b>{homologado_por}</b> em {data_h_str}."
            dados_assinatura = [
                [
                    Paragraph(f"<b>JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</b><br/><font size=7 color='#64748B'>NCE - Núcleo de Consultoria Estratégica</font><br/>{homologa_texto}", estilo_texto)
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
                    Paragraph(f"<b>JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</b><br/><font size=7 color='#64748B'>NCE - Núcleo de Consultoria Estratégica</font><br/>{homologa_texto}", estilo_texto),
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
