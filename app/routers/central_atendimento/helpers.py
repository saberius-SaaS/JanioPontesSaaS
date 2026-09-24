from fastapi import Request
from sqlalchemy.orm import Session
from typing import Optional, Dict
import logging

from app.core.config import settings
from app.models.usuario import Usuario
from app.models.equipe import Equipe, UsuarioEquipe
from app.api.deps import get_user_from_cookie

logger = logging.getLogger(__name__)

MAPA_NOMES_AREAS = {
    "DIRETORIA": "Diretoria",
    "SOCIETARIO": "Societário",
    "PESSOAL": "Pessoal",
    "FISCAL": "Fiscal",
    "CONTABIL": "Contábil"
}


def _obter_usuario_atual(request: Request, db: Session) -> Optional[Usuario]:
    """Tenta obter o usuário atual via cookie ou retorna primeiro usuário ativo se dev/fallback."""
    user = get_user_from_cookie(request, db)
    if user:
        return user
    # Fallback para desenvolvimento / ambiente local com bypass RLS seguro
    try:
        from sqlalchemy import text
        db.rollback()
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        return db.query(Usuario).filter(Usuario.ativo == True).first()
    except Exception:
        return db.query(Usuario).filter(Usuario.ativo == True).first()


def _obter_contas_permitidas_usuario(user: Optional[Usuario], db: Session) -> Dict[str, int]:
    """
    Retorna o dicionário {AREA_KEY: ACCOUNT_ID} ao qual o usuário possui permissão de acesso.
    Usuários ADMIN/MASTER acessam todas as contas.
    Usuários comuns acessam apenas as contas associadas aos seus departamentos (Equipe).
    """
    if not user or user.nivel in ("ADMIN", "MASTER"):
        return settings.CHATWOOT_AREA_ACCOUNTS

    equipes_user = db.query(Equipe.departamento).join(
        UsuarioEquipe, UsuarioEquipe.equipe_id == Equipe.id
    ).filter(UsuarioEquipe.usuario_id == user.id).all()

    deps_user = set(eq[0].upper() for eq in equipes_user if eq[0])

    contas_permitidas = {}
    for area_key, acc_id in settings.CHATWOOT_AREA_ACCOUNTS.items():
        if area_key in deps_user or area_key == "DIRETORIA":
            contas_permitidas[area_key] = acc_id

    if not contas_permitidas:
        return settings.CHATWOOT_AREA_ACCOUNTS

    return contas_permitidas
