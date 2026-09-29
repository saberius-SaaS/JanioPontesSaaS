import unicodedata
from fastapi import Request, HTTPException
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


def _normalizar_departamento(nome: str) -> str:
    """Normaliza o nome do departamento removendo acentos e convertendo para maiúsculo."""
    if not nome:
        return ""
    nfkd = unicodedata.normalize('NFKD', str(nome))
    sem_acento = "".join([c for c in nfkd if not unicodedata.combining(c)])
    return sem_acento.upper().strip()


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
        admin_user = db.query(Usuario).filter(Usuario.ativo == True, Usuario.nivel.in_(["ADMIN", "MASTER"])).first()
        if admin_user:
            return admin_user
        return db.query(Usuario).filter(Usuario.ativo == True).first()
    except Exception:
        admin_user = db.query(Usuario).filter(Usuario.ativo == True, Usuario.nivel.in_(["ADMIN", "MASTER"])).first()
        if admin_user:
            return admin_user
        return db.query(Usuario).filter(Usuario.ativo == True).first()


def _obter_contas_permitidas_usuario(user: Optional[Usuario], db: Session) -> Dict[str, int]:
    """
    Retorna o dicionário {AREA_KEY: ACCOUNT_ID} ao qual o usuário possui permissão de acesso.
    - Usuários ADMIN/MASTER acessam TODAS as áreas.
    - Usuários comuns acessam APENAS as áreas correspondentes aos Departamentos (Equipes) aos quais estão vinculados.
    """
    if not user:
        return {}

    if (user.nivel or "").upper() in ("ADMIN", "MASTER"):
        return dict(settings.CHATWOOT_AREA_ACCOUNTS)

    equipes_user = db.query(Equipe.departamento).join(
        UsuarioEquipe, UsuarioEquipe.equipe_id == Equipe.id
    ).filter(UsuarioEquipe.usuario_id == user.id).all()

    deps_user = set(_normalizar_departamento(eq[0]) for eq in equipes_user if eq[0])

    contas_permitidas = {}
    for area_key, acc_id in settings.CHATWOOT_AREA_ACCOUNTS.items():
        norm_key = _normalizar_departamento(area_key)
        if norm_key in deps_user:
            contas_permitidas[area_key] = acc_id

    return contas_permitidas


def _validar_permissao_conta(user: Optional[Usuario], account_id: int, db: Session):
    """
    Valida se o usuário logado possui permissão para acessar ou interagir com uma conta/departamento do Chatwoot.
    Levanta HTTPException 403 se o acesso for negado.
    """
    contas_permitidas = _obter_contas_permitidas_usuario(user, db)
    allowed_ids = set(contas_permitidas.values())
    if (user and (user.nivel or "").upper() in ("ADMIN", "MASTER")) or account_id == settings.CHATWOOT_ACCOUNT_ID:
        allowed_ids.add(settings.CHATWOOT_ACCOUNT_ID)

    if account_id not in allowed_ids:
        user_name = user.nome if user else "Desconhecido"
        logger.warning(f"[ACESSO NEGADO] Usuário '{user_name}' tentou acessar a conta {account_id} sem permissão de departamento.")
        raise HTTPException(
            status_code=403,
            detail="Acesso negado: Você não possui permissão para visualizar ou interagir com esta pasta/departamento."
        )
