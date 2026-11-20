"""
Módulo Facade de Geração de Parecer em PDF da Reforma Tributária (Padrão Facade P0).
Reexporta ReformaPdfGenerator mantendo 100% de compatibilidade retroativa com chamadores legados.
"""
from .pdf import ReformaPdfGenerator, get_pdf_styles, format_br

__all__ = ["ReformaPdfGenerator", "get_pdf_styles", "format_br"]
