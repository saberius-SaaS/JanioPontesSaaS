"""
Gerador do Parecer Técnico de Comparativo de Regimes Tributários (CFO) em PDF.
Utiliza ReportLab com layout institucional e memória de cálculo auditável completa.
"""
import io
from typing import Dict, Any, Optional

from app.core.timezone import agora_br
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

from .styles import get_pdf_styles
from .sections_header import build_cabecalho, build_dados_contribuinte, build_assinatura_tecnica
from .sections_cenarios import build_quadro_comparativo_geral, build_detalhamento_cenarios
from .sections_diagnostico import (
    build_veredito_e_economia, build_analise_fator_r, build_analise_evolutiva
)
from ..types import RelatorioComparativoResult, RelatorioComparativoEvolutivoResult


class ComparativoPdfGenerator:
    """Gera o documento formal em PDF do Parecer de Comparativo de Regimes Tributários."""

    @classmethod
    def gerar_parecer_pdf(
        cls,
        razao_social: str,
        cnpj: str,
        regime_atual: Optional[str],
        tipo_atividade: str,
        cnae: Optional[str],
        receita_bruta: float,
        folha_anual: float,
        fator_r: float,
        evolutivo: RelatorioComparativoEvolutivoResult,
    ) -> io.BytesIO:
        """Monta o documento PDF completo em memória e retorna o buffer de bytes."""
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=14 * mm,
            rightMargin=14 * mm,
            topMargin=12 * mm,
            bottomMargin=12 * mm,
            title=f"Parecer Comparativo Tributário - {razao_social}"
        )

        estilos = get_pdf_styles()
        elements = []
        agora = agora_br()
        relatorio_principal = evolutivo.quadro_ano_atual

        # 1. Cabeçalho Institucional
        elements.extend(build_cabecalho(agora, estilos))

        # 2. Título do Parecer
        elements.append(Paragraph(
            "PARECER TÉCNICO: COMPARATIVO DE REGIMES TRIBUTÁRIOS",
            estilos['titulo']
        ))
        elements.append(Paragraph(
            f"Análise Determinística de Carga Tributária — Simples Nacional, "
            f"Lucro Presumido e Lucro Real — Exercício {evolutivo.ano_atual}",
            estilos['subtitulo']
        ))
        elements.append(Spacer(1, 4 * mm))

        # 3. Dados do Contribuinte e Premissas
        elements.extend(build_dados_contribuinte(
            razao_social=razao_social,
            cnpj=cnpj,
            regime_atual=regime_atual,
            tipo_atividade=tipo_atividade,
            cnae=cnae,
            ano_vigencia=evolutivo.ano_atual,
            receita_bruta=receita_bruta,
            folha_anual=folha_anual,
            fator_r=fator_r,
            estilos=estilos
        ))

        # 4. Seção 1 — Quadro Comparativo Lado a Lado
        elements.extend(build_quadro_comparativo_geral(relatorio_principal, estilos))

        # 5. Seção 2 — Detalhamento / Memória de Cálculo por Regime
        elements.extend(build_detalhamento_cenarios(relatorio_principal, estilos))

        # 6. Seção 3 — Veredito e Economia
        elements.extend(build_veredito_e_economia(relatorio_principal, regime_atual, estilos))

        # 7. Seção 4 — Análise do Fator R (Apenas se elegível ao Simples Nacional e aplicável)
        simples_cenario = relatorio_principal.cenarios.get("SIMPLES_NACIONAL")
        simples_elegivel = simples_cenario.elegivel if simples_cenario else False
        fator_r_aplicavel = relatorio_principal.diagnostico_fator_r.get("aplicavel", True) and simples_elegivel

        num_secao = 4
        if fator_r_aplicavel:
            elements.extend(build_analise_fator_r(
                diagnostico_fator_r=relatorio_principal.diagnostico_fator_r,
                fator_r=fator_r,
                estilos=estilos,
                numero_secao=num_secao
            ))
            num_secao += 1

        # 8. Análise Evolutiva (Ano Atual vs Ano Seguinte)
        elements.extend(build_analise_evolutiva(evolutivo, estilos, numero_secao=num_secao))

        # 9. Assinatura Técnica e Disclaimer
        elements.extend(build_assinatura_tecnica(agora, estilos))

        # Compilar documento
        doc.build(elements)
        buffer.seek(0)
        return buffer
