"""
Gerador de Parecer Técnico Executivo da Reforma Tributária (PDF).
Utiliza ReportLab com layout institucional, rigor técnico contábil e memória auditável completa.
"""
import io
from datetime import datetime
from typing import Dict, Any, Optional

from app.core.timezone import agora_br
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

from .styles import get_pdf_styles
from .sections_header import build_cabecalho, build_dados_cliente, build_homologacao
from .sections_analise import (
    build_quadro_comparativo, build_sensibilidade_creditos, build_secao_b2b_simples
)
from .sections_transicao import build_cronograma_transicao, build_memoria_calculo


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

        estilos = get_pdf_styles()
        elements = []
        agora = agora_br()

        # 1. Cabeçalho Institucional
        elements.extend(build_cabecalho(agora, versao_parecer, estilos['subtitulo']))

        # 2. Título do Parecer
        elements.append(Paragraph("PARECER EXECUTIVO: IMPACTO DA REFORMA TRIBUTÁRIA (EC 132/2023)", estilos['titulo']))
        elements.append(Paragraph("Avaliação Técnica Determinística, Transição 2026-2033 e Memória de Cálculo Auditável", estilos['subtitulo']))
        elements.append(Spacer(1, 4 * mm))

        # 3. Dados do Contribuinte
        elements.extend(build_dados_cliente(
            razao_social=razao_social,
            cnpj=cnpj,
            regime_atual=regime_atual,
            cnae=cnae,
            setor=setor,
            estilo_texto=estilos['texto']
        ))

        # 4. Quadro Resumo Comparativo (Antes x Depois)
        quadro_elements, delta_nominal = build_quadro_comparativo(
            resultado_apuracao=resultado_apuracao,
            regime_atual=regime_atual,
            periodo_referencia=periodo_referencia,
            estilos=estilos
        )
        elements.extend(quadro_elements)

        # 5. Análise de Sensibilidade a Créditos & Break-Even
        elements.extend(build_sensibilidade_creditos(
            resultado_apuracao=resultado_apuracao,
            delta_nominal=delta_nominal,
            estilos=estilos
        ))

        # 6. Seção B2B & Simples Nacional (opcional)
        num_secao = 3
        b2b_elements, num_secao = build_secao_b2b_simples(
            resultado_apuracao=resultado_apuracao,
            num_secao=num_secao,
            estilos=estilos
        )
        elements.extend(b2b_elements)

        # 7. Cronograma da Curva de Transição (2026-2033)
        resumo = resultado_apuracao.get("resumo", {})
        tributo_atual = float(resumo.get("tributo_atual_anual", 0.0))
        cronograma = resultado_apuracao.get("cronograma_transicao", [])
        trans_elements, num_secao = build_cronograma_transicao(
            cronograma=cronograma,
            tributo_atual=tributo_atual,
            num_secao=num_secao,
            estilos=estilos
        )
        elements.extend(trans_elements)

        # 8. Memorial de Cálculo Auditável (7 Passos)
        memoria = resultado_apuracao.get("memoria_calculo", [])
        elements.extend(build_memoria_calculo(
            memoria=memoria,
            num_secao=num_secao,
            estilos=estilos
        ))

        # 9. Termo de Responsabilidade e Homologação Técnica
        elements.extend(build_homologacao(
            homologado_por=homologado_por,
            homologado_em=homologado_em,
            agora=agora,
            estilo_texto=estilos['texto']
        ))

        # Compilar documento
        doc.build(elements)
        buffer.seek(0)
        return buffer
