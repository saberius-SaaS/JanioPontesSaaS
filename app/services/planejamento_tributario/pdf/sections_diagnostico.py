"""
Seções de diagnóstico estratégico, Fator R, economia projetada,
análise evolutiva (Ano Atual vs Ano Seguinte) e veredito final
do Parecer PDF do Comparativo de Regimes Tributários (CFO).
"""
from typing import Dict, Any, List, Optional
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import Table, TableStyle, Paragraph, Spacer, KeepTogether

from .styles import (
    COR_PRIMARIA, COR_DESTAQUE, COR_SUAVE, COR_BORDA,
    COR_VERDE, COR_ALERTA, COR_OURO, COR_AZUL_INFO,
    format_br, format_pct
)
from ..types import RelatorioComparativoResult, RelatorioComparativoEvolutivoResult


def build_veredito_e_economia(
    relatorio: RelatorioComparativoResult,
    regime_atual: Optional[str],
    estilos: Dict[str, Any]
) -> List:
    """Seção 3: Veredito — Regime recomendado, economia estimada e alerta estratégico."""
    elements = []
    elements.append(Paragraph("3. VEREDITO — REGIME TRIBUTÁRIO RECOMENDADO", estilos['secao']))
    elements.append(Spacer(1, 2 * mm))

    regime_rec = relatorio.regime_recomendado
    economia = relatorio.economia_anual_estimada
    pct_eco = relatorio.percentual_economia
    alerta = relatorio.alerta_estrategico

    # Box do veredito
    cor_borda_box = COR_VERDE if economia > 0 else COR_AZUL_INFO
    dados_veredito = [
        [
            Paragraph(
                f"<font size=12 color='#065F46'>★</font>  "
                f"<b><font size=11 color='#065F46'>{regime_rec}</font></b>",
                estilos['veredito']
            )
        ],
        [
            Paragraph(
                f"<b>Economia Anual Estimada:</b> {format_br(economia)} "
                f"({format_pct(pct_eco)} de redução vs. referência)",
                estilos['texto']
            )
        ]
    ]

    if regime_atual:
        regime_ref_cenario = None
        for c in relatorio.cenarios.values():
            if c.elegivel and regime_atual.upper() in c.regime.upper():
                regime_ref_cenario = c
                break
        if regime_ref_cenario:
            dados_veredito.append([
                Paragraph(
                    f"<font size=7 color='#64748B'><b>Referência (regime vigente {regime_atual}):</b> "
                    f"Total tributos: {format_br(regime_ref_cenario.total_tributos)} | "
                    f"Alíq. efetiva: {format_pct(regime_ref_cenario.aliquota_efetiva * 100)}</font>",
                    estilos['texto']
                )
            ])

    t_ver = Table(dados_veredito, colWidths=[172 * mm])
    t_ver.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 1.5, cor_borda_box),
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#F0FDF4")),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
    ]))
    elements.append(KeepTogether([t_ver]))
    elements.append(Spacer(1, 3 * mm))

    # Alerta estratégico
    if alerta:
        elements.append(Paragraph(
            f"<b>Alerta Estratégico:</b> {alerta}", estilos['texto']
        ))
        elements.append(Spacer(1, 3 * mm))

    return elements


def build_analise_fator_r(
    diagnostico_fator_r: Dict[str, Any],
    fator_r: float,
    estilos: Dict[str, Any],
    numero_secao: int = 4
) -> List:
    """Seção 4: Análise do Fator R e estratégia de pró-labore."""
    if not diagnostico_fator_r.get("aplicavel", True):
        return []

    elements = []
    elements.append(Paragraph(f"{numero_secao}. ANÁLISE DO FATOR R — ESTRATÉGIA DE PRÓ-LABORE", estilos['secao']))
    elements.append(Spacer(1, 2 * mm))

    enquadrado = diagnostico_fator_r.get("enquadrado_anexo_iii", False)
    folha_atual = diagnostico_fator_r.get("folha_atual", 0.0)
    folha_minima = diagnostico_fator_r.get("folha_minima_necessaria", 0.0)
    orientacao = diagnostico_fator_r.get("orientacao", "")

    if enquadrado:
        margem = diagnostico_fator_r.get("margem_seguranca_anual", 0.0)
        cor_status = COR_VERDE
        status_text = "✓ ENQUADRADO NO ANEXO III (Alíquotas Reduzidas)"
        detalhe_extra = f"Margem de segurança anual: <b>{format_br(margem)}</b>"
    else:
        aumento_anual = diagnostico_fator_r.get("aumento_necessario_anual", 0.0)
        aumento_mensal = diagnostico_fator_r.get("aumento_necessario_mensal", 0.0)
        cor_status = COR_ALERTA
        status_text = "✗ NÃO ENQUADRADO NO ANEXO III (Anexo V — Alíquotas Majoradas)"
        detalhe_extra = (
            f"Aumento necessário na folha: <b>{format_br(aumento_anual)}/ano</b> "
            f"({format_br(aumento_mensal)}/mês de pró-labore adicional)"
        )

    dados_fator = [
        [
            Paragraph("<b>Fator R Apurado</b>", estilos['tabela_th']),
            Paragraph("<b>Folha Atual (Anual)</b>", estilos['tabela_th']),
            Paragraph("<b>Folha Mínima p/ Anexo III</b>", estilos['tabela_th']),
            Paragraph("<b>Status</b>", estilos['tabela_th']),
        ],
        [
            Paragraph(f"<b>{format_pct(fator_r * 100)}</b>", estilos['tabela_td_dir']),
            Paragraph(format_br(folha_atual), estilos['tabela_td_dir']),
            Paragraph(format_br(folha_minima), estilos['tabela_td_dir']),
            Paragraph(
                f"<font color='{cor_status.hexval()}'><b>{status_text}</b></font>",
                estilos['tabela_td']
            ),
        ]
    ]
    t_fr = Table(dados_fator, colWidths=[25 * mm, 35 * mm, 40 * mm, 82 * mm])
    t_fr.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), COR_PRIMARIA),
        ('GRID', (0, 0), (-1, -1), 0.5, COR_BORDA),
        ('BACKGROUND', (0, 1), (-1, 1), COR_SUAVE),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    elements.append(t_fr)
    elements.append(Spacer(1, 2 * mm))

    elements.append(Paragraph(detalhe_extra, estilos['texto']))
    if orientacao:
        elements.append(Paragraph(
            f"<font size=7 color='#64748B'><i>{orientacao}</i></font>",
            estilos['nota_rodape']
        ))
    elements.append(Spacer(1, 4 * mm))

    return elements


def build_analise_evolutiva(
    evolutivo: RelatorioComparativoEvolutivoResult,
    estilos: Dict[str, Any],
    numero_secao: int = 5
) -> List:
    """Análise evolutiva (Ano Atual vs Ano Seguinte) com diagnóstico de transição."""
    elements = []
    elements.append(Paragraph(
        f"{numero_secao}. ANÁLISE EVOLUTIVA — PROJEÇÃO DE TRANSIÇÃO (REFORMA TRIBUTÁRIA)",
        estilos['secao']
    ))
    elements.append(Spacer(1, 2 * mm))

    qa = evolutivo.quadro_ano_atual
    qs = evolutivo.quadro_ano_seguinte

    # Encontra o cenário vencedor de cada ano
    def _total_vencedor(rel: RelatorioComparativoResult) -> float:
        for c in rel.cenarios.values():
            if c.elegivel and c.regime.upper() == rel.regime_recomendado.upper():
                return c.total_tributos
        return 0.0

    total_atual = _total_vencedor(qa)
    total_seguinte = _total_vencedor(qs)
    variacao = total_seguinte - total_atual
    cor_var = COR_ALERTA if variacao > 0 else COR_VERDE
    sinal_var = "+" if variacao > 0 else ""

    dados_evol = [
        [
            Paragraph("", estilos['tabela_th']),
            Paragraph(f"<b>{evolutivo.ano_atual}</b>", estilos['tabela_th']),
            Paragraph(f"<b>{evolutivo.ano_seguinte}</b><br/>"
                       f"<font size=5.5 color='#CBD5E1'>(Cresc. {format_pct(evolutivo.crescimento_receita_pct)})</font>",
                       estilos['tabela_th']),
            Paragraph("<b>Variação</b>", estilos['tabela_th']),
        ],
        [
            Paragraph("<b>Regime Recomendado</b>", estilos['tabela_td']),
            Paragraph(f"<b>{qa.regime_recomendado}</b>", estilos['tabela_td_centro']),
            Paragraph(f"<b>{qs.regime_recomendado}</b>", estilos['tabela_td_centro']),
            Paragraph(
                "<font color='#991B1B'><b>⚠ Virada de Regime</b></font>" if evolutivo.houve_virada_regime
                else "<font color='#059669'><b>✓ Mantém</b></font>",
                estilos['tabela_td_centro']
            ),
        ],
        [
            Paragraph("<b>Carga Tributária Total</b>", estilos['tabela_td']),
            Paragraph(format_br(total_atual), estilos['tabela_td_dir']),
            Paragraph(format_br(total_seguinte), estilos['tabela_td_dir']),
            Paragraph(
                f"<font color='{cor_var.hexval()}'><b>{sinal_var}{format_br(variacao)}</b></font>",
                estilos['tabela_td_dir']
            ),
        ],
        [
            Paragraph("<b>Alíquota Efetiva</b>", estilos['tabela_td']),
            Paragraph(format_pct(
                next((c.aliquota_efetiva * 100 for c in qa.cenarios.values()
                      if c.elegivel and c.regime.upper() == qa.regime_recomendado.upper()), 0.0)
            ), estilos['tabela_td_dir']),
            Paragraph(format_pct(
                next((c.aliquota_efetiva * 100 for c in qs.cenarios.values()
                      if c.elegivel and c.regime.upper() == qs.regime_recomendado.upper()), 0.0)
            ), estilos['tabela_td_dir']),
            Paragraph("", estilos['tabela_td']),
        ],
        [
            Paragraph("<b>Economia vs. Referência</b>", estilos['tabela_td']),
            Paragraph(format_br(qa.economia_anual_estimada), estilos['tabela_td_dir']),
            Paragraph(format_br(qs.economia_anual_estimada), estilos['tabela_td_dir']),
            Paragraph("", estilos['tabela_td']),
        ],
    ]

    t_evol = Table(dados_evol, colWidths=[42 * mm, 40 * mm, 50 * mm, 50 * mm])
    t_evol.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), COR_DESTAQUE),
        ('GRID', (0, 0), (-1, -1), 0.5, COR_BORDA),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, COR_SUAVE]),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    elements.append(t_evol)
    elements.append(Spacer(1, 3 * mm))

    # Diagnóstico de transição
    diag = evolutivo.diagnostico_transicao
    if diag:
        cor_box = COR_ALERTA if evolutivo.houve_virada_regime else COR_VERDE
        dados_diag = [[
            Paragraph(f"<b>Diagnóstico de Transição:</b> {diag}", estilos['texto'])
        ]]
        t_diag = Table(dados_diag, colWidths=[172 * mm])
        t_diag.setStyle(TableStyle([
            ('BOX', (0, 0), (-1, -1), 1, cor_box),
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#FFFBEB") if evolutivo.houve_virada_regime else colors.HexColor("#F0FDF4")),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ]))
        elements.append(KeepTogether([t_diag]))

    elements.append(Spacer(1, 4 * mm))
    return elements
