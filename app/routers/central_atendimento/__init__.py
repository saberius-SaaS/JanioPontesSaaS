from fastapi import APIRouter

from . import quick_replies, contacts, conversations, messages, metrics, dictionary

from .quick_replies import router as quick_replies_router
from .contacts import router as contacts_router
from .conversations import router as conversations_router
from .messages import router as messages_router
from .metrics import router as metrics_router
from .dictionary import router as dictionary_router

router = APIRouter(prefix="/api/central", tags=["Central de Atendimento Headless"])

router.include_router(quick_replies_router)
router.include_router(contacts_router)
router.include_router(conversations_router)
router.include_router(messages_router)
router.include_router(metrics_router)
router.include_router(dictionary_router)

