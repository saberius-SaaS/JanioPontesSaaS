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


def _parse_timestamp(val) -> int:
    """Converte com segurança diferentes formatos de data/timestamp (Unix seg/ms, ISO-8601, string) para Unix timestamp inteiro em segundos."""
    if not val:
        return 0
    if isinstance(val, (int, float)):
        ts = int(val)
        if ts > 100_000_000_000:
            return ts // 1000
        return ts
    if isinstance(val, str):
        val = val.strip()
        if val.isdigit():
            ts = int(val)
            if ts > 100_000_000_000:
                return ts // 1000
            return ts
        try:
            from datetime import datetime
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            return int(dt.timestamp())
        except Exception:
            return 0
    return 0


def _is_incoming_message(msg: dict) -> bool:
    """Verifica de forma exaustiva se uma mensagem foi enviada pelo cliente (incoming)."""
    if not isinstance(msg, dict):
        return False
    m_type = msg.get("message_type")
    if m_type in (0, "0", "incoming"):
        return True
    s_type = str(msg.get("sender_type") or "").lower()
    if s_type in ("contact", "contact_inbox"):
        return True
    sender = msg.get("sender")
    if isinstance(sender, dict):
        if str(sender.get("type") or "").lower() == "contact":
            return True
    return False


def _is_outgoing_message(msg: dict) -> bool:
    """Verifica de forma exaustiva se uma mensagem foi enviada pela empresa/atendente (outgoing)."""
    if not isinstance(msg, dict):
        return False
    m_type = msg.get("message_type")
    if m_type in (1, "1", "outgoing"):
        return True
    s_type = str(msg.get("sender_type") or "").lower()
    if s_type in ("user", "agent"):
        return True
    sender = msg.get("sender")
    if isinstance(sender, dict):
        if str(sender.get("type") or "").lower() in ("user", "agent"):
            return True
    return False


def _calcular_can_reply_conversa(conv_dict: Optional[dict] = None, messages: Optional[list] = None) -> bool:
    """
    Calcula se a janela de 24 horas da Meta para WhatsApp está aberta.
    
    Regras:
    1. Se o Chatwoot informou explicitamente can_reply=False no objeto da conversa, respeita False.
    2. Se houver mensagens na conversa:
       - Procura a mensagem incoming mais recente enviada pelo cliente.
       - Se a mensagem do cliente tiver mais de 24 horas (86400s), a janela está expirada (False).
       - Se houver mensagem do cliente nas últimas 24h, verifica se alguma mensagem posterior falhou
         com erro de re-engagement (131047). Falhas anteriores à resposta do cliente são ignoradas.
    3. Se não houver mensagem incoming no histórico recente carregado:
       - Verifica se alguma mensagem enviada falhou com erro de re-engagement 131047 (False).
       - Caso contrário, mantém a conversa aberta (True).
    4. Notas privadas e logs de templates são ignorados na verificação de falha de envio.
    """
    import time
    conv_dict = conv_dict or {}
    msg_list = messages
    if msg_list is None:
        msg_list = conv_dict.get("messages") or []
        if not msg_list and conv_dict.get("last_non_activity_message"):
            msg_list = [conv_dict.get("last_non_activity_message")]

    now_ts = int(time.time())

    # 1. Se o Chatwoot informou explicitamente can_reply=False no objeto da conversa, respeita False
    if conv_dict.get("can_reply") is False:
        return False

    # 2. Se não há mensagens para analisar, default é True
    if not msg_list:
        return conv_dict.get("can_reply", True)

    last_incoming_ts = 0
    last_incoming_idx = -1

    for idx, msg in enumerate(msg_list):
        if not isinstance(msg, dict):
            continue
        if _is_incoming_message(msg):
            ts = _parse_timestamp(msg.get("created_at"))
            if ts >= last_incoming_ts:
                last_incoming_ts = ts
                last_incoming_idx = idx

    # 3. Se nenhuma mensagem do cliente foi encontrada no histórico recente carregado:
    if last_incoming_idx == -1:
        for msg in msg_list:
            if not isinstance(msg, dict):
                continue
            if _is_outgoing_message(msg):
                m_status = str(msg.get("status") or "").lower()
                c_attrs = msg.get("content_attributes") or {}
                ext_err = str(c_attrs.get("external_error") or "").lower()
                if msg.get("private") or c_attrs.get("is_template_log"):
                    continue
                if m_status == "failed" and ("131047" in ext_err or "re-engagement" in ext_err):
                    return False
        return True

    # 4. Se a última mensagem do cliente foi há mais de 24 horas (86400s):
    if last_incoming_ts > 0 and (now_ts - last_incoming_ts) > 86400:
        return False

    # 5. Verifica se POSTERIORMENTE à última mensagem do cliente houve falha na entrega da Meta (erro 131047)
    for msg in msg_list[last_incoming_idx + 1:]:
        if not isinstance(msg, dict):
            continue
        if _is_outgoing_message(msg):
            m_status = str(msg.get("status") or "").lower()
            c_attrs = msg.get("content_attributes") or {}
            ext_err = str(c_attrs.get("external_error") or "").lower()

            if msg.get("private") or c_attrs.get("is_template_log"):
                continue
            if m_status == "failed" and ("131047" in ext_err or "re-engagement" in ext_err):
                return False

    return True
