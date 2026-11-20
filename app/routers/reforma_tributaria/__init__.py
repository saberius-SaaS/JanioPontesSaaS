from fastapi import APIRouter

from ._shared import templates, _obter_ou_criar_parametros
from .analise_routes import (
    router as analise_router,
    pagina_reforma_tributaria,
    obter_dados_cliente,
    consultar_dados_cnpj,
)
from .relatorios_routes import (
    router as relatorios_router,
    obter_checklist_relatorios,
    upload_relatorios,
    reprocessar_relatorios,
    confirmar_extracao,
    remover_relatorio,
)
from .simulador_routes import (
    router as simulador_router,
    simular_impacto_reforma,
    salvar_dossie_cliente,
)
from .parecer_routes import (
    router as parecer_router,
    salvar_snapshot,
    toggle_portal_cliente,
    homologar_simulacao,
    excluir_simulacao,
    sincronizar_normas_oficiais,
    baixar_parecer_pdf,
)

router = APIRouter(tags=["Reforma Tributária"])
router.include_router(analise_router)
router.include_router(relatorios_router)
router.include_router(simulador_router)
router.include_router(parecer_router)

__all__ = [
    "router",
    "templates",
    "_obter_ou_criar_parametros",
    "pagina_reforma_tributaria",
    "obter_dados_cliente",
    "consultar_dados_cnpj",
    "obter_checklist_relatorios",
    "upload_relatorios",
    "reprocessar_relatorios",
    "confirmar_extracao",
    "remover_relatorio",
    "simular_impacto_reforma",
    "salvar_dossie_cliente",
    "salvar_snapshot",
    "toggle_portal_cliente",
    "homologar_simulacao",
    "excluir_simulacao",
    "sincronizar_normas_oficiais",
    "baixar_parecer_pdf",
]
