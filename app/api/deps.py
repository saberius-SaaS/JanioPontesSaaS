import hmac
import os
from typing import Optional

from fastapi import Depends, HTTPException, Request, Header, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError, TimeoutError as SATimeoutError
from sqlalchemy.orm import Session
from sqlalchemy import text

from app import models
from app.core.config import settings
from app.database import get_db

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl="/auth/login"
)

SCHEDULER_API_KEY = os.getenv("SCHEDULER_API_KEY", "dev-scheduler-key-change-me")


def get_current_user(
    db: Session = Depends(get_db), token: str = Depends(reusable_oauth2)
) -> models.Usuario:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        user_id = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Não foi possível validar as credenciais",
            )
    except (jwt.JWTError, ValidationError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Não foi possível validar as credenciais",
        )
        
    user = db.query(models.Usuario).filter(models.Usuario.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
        
    is_imp = payload.get("is_impersonating")
    if is_imp:
        user.is_impersonating = True
        user.real_admin_id = payload.get("real_admin_id")
        
    # ATIVAÇÃO DO ROW-LEVEL SECURITY (RLS)
    db.info["tenant_id"] = str(user.tenant_id)
    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{str(user.tenant_id)}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        # SQLite em ambiente de teste não suporta SET LOCAL
        pass
    
    return user


def get_current_active_user(
    current_user: models.Usuario = Depends(get_current_user),
) -> models.Usuario:
    if not current_user.ativo:
        raise HTTPException(status_code=400, detail="Usuário inativo")
    return current_user


def get_user_from_cookie(request: Request, db: Session = Depends(get_db)) -> Optional[models.Usuario]:
    """
    Extrai o JWT do cookie '__session' para páginas SSR (Jinja2).
    Retorna o usuário ou None (para redirecionar ao login).
    """
    token = request.cookies.get("__session")
    if not token:
        return None
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            return None
    except JWTError:
        return None

    def _query_user():
        db.info["bypass_rls"] = True
        try:
            db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        except SQLAlchemyError:
            db.rollback()
        return db.query(models.Usuario).filter(models.Usuario.id == user_id).first()

    try:
        try:
            user = _query_user()
        except SATimeoutError:
            raise
        except SQLAlchemyError:
            db.rollback()
            user = _query_user()
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Banco de dados temporariamente indisponível. Recarregue a página em instantes."
        )

    if user:
        # Impersonation support (cleanup)
        is_imp = payload.get("is_impersonating")
        if is_imp:
            user.is_impersonating = True
            user.real_admin_id = payload.get("real_admin_id")

        # Agora que temos o tenant, ativa o isolamento correto para as queries seguintes
        db.info["bypass_rls"] = False
        db.info["tenant_id"] = str(user.tenant_id)
        try:
            db.execute(text(f"SET LOCAL app.current_tenant = '{str(user.tenant_id)}';"))
            db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
        except SQLAlchemyError:
            db.rollback()
    return user


def require_login(request: Request, db: Session = Depends(get_db)) -> models.Usuario:
    """
    Dependency para rotas SSR que exigem login.
    Redireciona para /login se não autenticado.
    """
    user = get_user_from_cookie(request, db)
    if not user:
        if request.url.path.startswith("/api/"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sessão expirada. Faça login novamente.",
            )
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Location": "/login"}
        )
    if not user.ativo:
        raise HTTPException(status_code=400, detail="Usuário inativo")

    # Injeta a contagem de pendências de comunicação no request.state para renderização SSR imediata
    try:
        from app.services.comunicacao_service import contar_pendencias_usuario
        request.state.comunicacoes_pendentes_count = contar_pendencias_usuario(db, user.tenant_id, user.id)
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        request.state.comunicacoes_pendentes_count = 0

    return user


# ==========================================
# Autenticação do Portal do Cliente
# ==========================================

def get_cliente_from_cookie(request: Request) -> Optional[dict]:
    """
    Extrai o JWT do cookie '__session' para o Portal do Cliente.
    Retorna um dicionário com tenant_id e cliente_nome, ou None.
    """
    token = request.cookies.get("__session")
    if not token:
        return None
    try:
        from jose import jwt
        from app.core.config import settings
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        cliente_nome = payload.get("cliente")
        tenant_id = payload.get("tenant_id")
        email_usuario = payload.get("email_usuario", "")
        magic_link = payload.get("magic_link", False)
        cliente_id = payload.get("cliente_id")
        admin_sub = payload.get("sub")
        is_admin = False

        if admin_sub:
            try:
                from app.database import SessionLocal
                from app.models import Usuario
                from sqlalchemy import text
                db_sub = SessionLocal()
                try:
                    db_sub.execute(text("SET LOCAL app.bypass_rls = 'on';"))
                    u_sub = db_sub.query(Usuario).filter(Usuario.id == admin_sub).first()
                    if u_sub:
                        if u_sub.nivel in ("ADMIN", "MASTER"):
                            is_admin = True
                        if not email_usuario and u_sub.email:
                            email_usuario = u_sub.email.strip().lower()
                finally:
                    db_sub.close()
            except Exception:
                pass

        if not cliente_nome or not tenant_id:
            return None

        if not cliente_id:
            # Fallback para sessoes antigas: buscar o ID pelo nome no banco
            from app.database import SessionLocal
            from app.models import Cliente
            from sqlalchemy import text
            db = SessionLocal()
            try:
                db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
                c_obj = db.query(Cliente).filter(Cliente.cliente == cliente_nome, Cliente.tenant_id == tenant_id).first()
                if c_obj:
                    cliente_id = str(c_obj.id)
            finally:
                db.close()

        return {
            "cliente": cliente_nome,
            "cliente_id": cliente_id,
            "tenant_id": tenant_id,
            "email_usuario": email_usuario,
            "magic_link": magic_link,
            "admin_sub": admin_sub,
            "is_admin": is_admin
        }
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"Erro ao decodificar token do cliente: {e}")
        return None

def require_cliente_login(request: Request):
    """
    Exige que o cliente esteja logado para acessar rotas do /portal.
    Se não estiver, redireciona para uma tela de aviso ou login.
    """
    cliente_data = get_cliente_from_cookie(request)
    if not cliente_data:
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Location": "/portal/login"}
        )
    return cliente_data


def require_admin(current_user: models.Usuario = Depends(require_login)) -> models.Usuario:
    """
    Dependency para rotas SSR que exigem nível ADMIN.
    """
    if current_user.nivel != "ADMIN" and current_user.nivel != "MASTER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito apenas a administradores."
        )
    return current_user



def verify_scheduler_key(x_scheduler_key: str = Header(None)) -> bool:
    """
    Protege as rotas de CRON/Scheduler com uma chave secreta.
    O Cloud Scheduler envia este header em cada chamada.
    """
    if not x_scheduler_key or not hmac.compare_digest(x_scheduler_key, SCHEDULER_API_KEY):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chave de agendamento inválida"
        )
    return True
