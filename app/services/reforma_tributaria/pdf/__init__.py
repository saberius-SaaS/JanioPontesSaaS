"""
Pacote modular de geração de relatórios e pareceres em PDF da Reforma Tributária.
"""
from .generator import ReformaPdfGenerator
from .styles import get_pdf_styles, format_br

__all__ = ["ReformaPdfGenerator", "get_pdf_styles", "format_br"]
