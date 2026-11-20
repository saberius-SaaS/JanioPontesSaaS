"""
Facade de Compatibilidade Retroativa para o Portal do Cliente.
O código foi refatorado e modularizado no pacote app/routers/portal/
"""
from app.routers.portal._shared import templates, validar_documento, meses_pt
from app.routers.portal.auth_routes import (
    router as auth_router,
    acesso_magico,
    portal_login,
    portal_auth,
    portal_logout
)
from app.routers.portal.documentos_routes import (
    router as documentos_router,
    portal_dashboard,
    portal_documento,
    portal_download,
    portal_repositorio
)
from app.routers.portal.solicitacoes_routes import (
    router as solicitacoes_router,
    portal_solicitacoes_list,
    portal_solicitacao_view,
    portal_solicitacao_reply
)
from app.routers.portal.financeiro_routes import (
    router as financeiro_router,
    portal_analise_financeira
)
from app.routers.portal.preview_routes import (
    router as preview_router,
    portal_preview_dashboard,
    portal_preview_repositorio,
    portal_preview_solicitacoes,
    portal_preview_solicitacao_view,
    portal_preview_analise_financeira
)
from app.routers.portal.mei_routes import (
    router as mei_router,
    portal_meu_mei,
    portal_preview_meu_mei,
    portal_meu_mei_upload_extrato
)
from app.routers.portal import router

__all__ = [
    "router",
    "templates",
    "validar_documento",
    "meses_pt",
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
