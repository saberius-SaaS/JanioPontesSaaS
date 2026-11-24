from fastapi import APIRouter

from ._shared import templates, validar_documento, meses_pt, is_cliente_mei
from .auth_routes import (
    router as auth_router,
    acesso_magico,
    portal_login,
    portal_auth,
    portal_logout
)
from .documentos_routes import (
    router as documentos_router,
    portal_dashboard,
    portal_documento,
    portal_download,
    portal_repositorio
)
from .solicitacoes_routes import (
    router as solicitacoes_router,
    portal_solicitacoes_list,
    portal_solicitacao_view,
    portal_solicitacao_reply
)
from .financeiro_routes import (
    router as financeiro_router,
    portal_analise_financeira
)
from .preview_routes import (
    router as preview_router,
    portal_preview_dashboard,
    portal_preview_repositorio,
    portal_preview_solicitacoes,
    portal_preview_solicitacao_view,
    portal_preview_analise_financeira
)
from .mei_routes import (
    router as mei_router,
    portal_meu_mei,
    portal_preview_meu_mei,
    portal_meu_mei_upload_extrato
)

router = APIRouter()
router.include_router(auth_router)
router.include_router(documentos_router)
router.include_router(solicitacoes_router)
router.include_router(financeiro_router)
router.include_router(preview_router)
router.include_router(mei_router)

__all__ = [
    "router",
    "templates",
    "validar_documento",
    "meses_pt",
    "is_cliente_mei",
    "acesso_magico",
    "portal_login",
    "portal_auth",
    "portal_logout",
    "portal_dashboard",
    "portal_documento",
    "portal_download",
    "portal_repositorio",
    "portal_solicitacoes_list",
    "portal_solicitacao_view",
    "portal_solicitacao_reply",
    "portal_analise_financeira",
    "portal_preview_dashboard",
    "portal_preview_repositorio",
    "portal_preview_solicitacoes",
    "portal_preview_solicitacao_view",
    "portal_preview_analise_financeira",
    "portal_meu_mei",
    "portal_preview_meu_mei",
    "portal_meu_mei_upload_extrato",
]
