"""
Componentes do cronograma de transição (2026-2033) e memorial de cálculo determinístico em PDF.
"""
from typing import Dict, Any, List, Tuple
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import Table, TableStyle, Paragraph, Spacer, KeepTogether
from reportlab.lib.styles import ParagraphStyle

from .styles import COR_DESTAQUE, COR_SUAVE, COR_BORDA, format_br


def build_cronograma_transicao(
    cronograma: List[Dict[str, Any]],
    tributo_atual: float,
    num_secao: int,
    estilos: Dict[str, Any]
) -> Tuple[List, int]:
    """Monta a tabela da curva de transição progressiva 2026-2033 (ADCT EC 132/2023)."""
    elements = []
    elements.append(Paragraph(f"{num_secao}. CRONOGRAMA DA CURVA DE TRANSIÇÃO PROGRESSIVA (ADCT - EC 132/2023)", estilos['secao']))
    novo_num_secao = num_secao + 1

    linhas_transicao = [
        [
            Paragraph("Ano", estilos['tabela_th']),
            Paragraph("Marco Legal Constitucional", estilos['tabela_th']),
            Paragraph("CBS (%)", estilos['tabela_th']),
            Paragraph("IBS (%)", estilos['tabela_th']),
            Paragraph("Fase de Extinção<br/><font size=6 color='#CBD5E1'>Tributos Antigos</font>", estilos['tabela_th']),
            Paragraph("Custo Anual Estimado", estilos['tabela_th']),
            Paragraph("Impacto Anual<br/>(Ganho/Perda)", estilos['tabela_th'])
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
            Paragraph(str(item.get("ano")), estilos['tabela_td']),
            Paragraph(item.get("descricao", ""), estilos['tabela_td']),
            Paragraph(f"{item.get('aliquota_cbs_percentual', 0.0):.2f}%", estilos['tabela_td_dir']),
            Paragraph(f"{item.get('aliquota_ibs_percentual', 0.0):.2f}%", estilos['tabela_td_dir']),
            Paragraph(txt_extincao, estilos['tabela_td_dir']),
            Paragraph(format_br(valor_estimado), estilos['tabela_td_dir']),
            Paragraph(txt_impacto, estilos['tabela_td_dir'])
        ])

    t_trans = Table(linhas_transicao, colWidths=[13 * mm, 47 * mm, 17 * mm, 17 * mm, 25 * mm, 28 * mm, 35 * mm])
    t_trans.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), COR_DESTAQUE),
        ('GRID', (0, 0), (-1, -1), 0.5, COR_BORDA),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, COR_SUAVE]),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE')
    ]))
    elements.append(t_trans)
    nota_trans = (
        "<font size=6.2 color='#64748B'>* <b>Nota Técnica (ADCT arts. 129 e 130):</b> "
        "De 2029 a 2032 o ICMS/ISS reduzem-se em 10% a.a. com introdução proporcional do IBS (10% a 40%). "
        "Em 2033 extinguem-se os 60% restantes dos tributos antigos com vigência de 100% do IBS pleno.</font>"
    )
    elements.append(Paragraph(nota_trans, estilos['texto']))
    elements.append(Spacer(1, 3 * mm))

    return elements, novo_num_secao


def build_memoria_calculo(
    memoria: List[Dict[str, Any]],
    num_secao: int,
    estilos: Dict[str, Any]
) -> List:
    """Monta o memorial de cálculo auditável com os passos determinísticos e fundamentos legais."""
    elements = []
    elements.append(KeepTogether([
        Paragraph(f"{num_secao}. MEMORIAL DE CÁLCULO DETERMINÍSTICO (AUDITORIA PASSO A PASSO)", estilos['secao']),
        Paragraph("Demonstrativo do cálculo passo a passo fundamentado nos dispositivos legais pertinentes:", estilos['subtitulo']),
        Spacer(1, 2 * mm)
    ]))

    for p in memoria:
        bloco_passo = [
            [
                Paragraph(f"<b>Passo {p.get('passo')}: {p.get('titulo')}</b>", estilos['texto']),
                Paragraph(f"<font color='#6366F1'>{p.get('fundamento_legal')}</font>", ParagraphStyle('PFund', parent=estilos['tabela_td_dir']))
            ],
            [
                Paragraph(f"<b>Fórmula:</b> {p.get('formula')}<br/><b>Memória:</b> {p.get('memoria_calculo')}", estilos['tabela_td']),
                Paragraph(f"<b>Subtotal:</b> {p.get('subtotal')}", estilos['tabela_td_dir'])
            ]
        ]
        t_passo = Table(bloco_passo, colWidths=[130 * mm, 52 * mm])
        t_passo.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#EEF2F6")),
            ('BOX', (0, 0), (-1, -1), 0.5, COR_BORDA),
            ('TOPPADDING', (0, 0), (-1, -1), 2.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5)
        ]))
        elements.append(KeepTogether([t_passo, Spacer(1, 2 * mm)]))

    return elements
