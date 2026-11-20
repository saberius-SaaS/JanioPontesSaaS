import uuid
from sqlalchemy.orm import Session
from sqlalchemy import select
from fastapi.templating import Jinja2Templates

from app.models.reforma_tributaria import ParametrosReforma
from app.services.reforma_tributaria import NormativeSyncService
from app.core.timezone import formatar_brasilia

templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia


def _obter_ou_criar_parametros(db: Session, tenant_id: uuid.UUID) -> ParametrosReforma:
    """Busca os parâmetros do tenant ou inicializa com os padrões oficiais."""
    stmt = select(ParametrosReforma).where(ParametrosReforma.tenant_id == tenant_id)
    params = db.execute(stmt).scalars().first()
    if not params:
        NormativeSyncService.sincronizar_parametros_oficiais(db, tenant_id, "Sistema (Auto-Init)")
        params = db.execute(stmt).scalars().first()
    return params
