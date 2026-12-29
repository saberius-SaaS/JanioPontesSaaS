"""
Pacote de roteadores da Integração Domínio Sistemas.
"""
from fastapi import APIRouter

from app.routers.dominio.agent_api import router as agent_router
from app.routers.dominio.auditoria_routes import router as auditoria_router
from app.routers.dominio.dapi_routes import router as dapi_router
from app.routers.dominio.dctfweb_routes import router as dctfweb_router
from app.routers.dominio.hub_routes import router as hub_router
from app.routers.dominio.mesa_routes import router as mesa_router
from app.routers.dominio.scheduler_routes import router as scheduler_router
from app.routers.dominio.simples_routes import router as simples_router
from app.routers.dominio.sped_routes import router as sped_router

router = APIRouter()
router.include_router(agent_router)
router.include_router(hub_router)
router.include_router(auditoria_router)
router.include_router(dapi_router)
router.include_router(dctfweb_router)
router.include_router(scheduler_router)
router.include_router(mesa_router)
router.include_router(simples_router)
router.include_router(sped_router)

__all__ = ["router"]
