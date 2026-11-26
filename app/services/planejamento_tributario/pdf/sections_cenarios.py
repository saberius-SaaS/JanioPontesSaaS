"""
Fachada retrocompatível para as seções de cenários e quadro comparativo do Parecer PDF.
Reexporta o quadro comparativo consolidado e o detalhamento analítico por regime.
"""
from .sections_quadro import (
    build_quadro_comparativo_geral,
    _cor_regime,
    _badge_recomendado
)
from .sections_detalhamento import build_detalhamento_cenarios

__all__ = [
    "build_quadro_comparativo_geral",
    "build_detalhamento_cenarios",
    "_cor_regime",
    "_badge_recomendado",
]
