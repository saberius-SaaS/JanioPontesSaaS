"""
Módulo de geração de Parecer PDF do Comparativo de Regimes Tributários (CFO).
"""
from .generator import ComparativoPdfGenerator
from .styles import get_pdf_styles, format_br

__all__ = ["ComparativoPdfGenerator", "get_pdf_styles", "format_br"]
