import logging
import re
import time
from typing import Optional, Any
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from app.models.cliente import Cliente
from app.models.contato import Contato

logger = logging.getLogger(__name__)

MENSAGEM_PADRAO_ENCERRAMENTO = (
    "Seu atendimento foi concluído! Agradecemos o contato. "
    "Caso precise de mais algum suporte ou tenha novas dúvidas, basta nos enviar uma mensagem por aqui."
)

# Cache em memória por chave de filtro (TTL = 6 segundos)
_CONVERSAS_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL = 6.0

# Cache em memória do mapa de telefones (últimos 8 dígitos -> Detalhes do contato)
_TELEFONES_MAPA_CACHE: tuple[float, dict[str, dict[str, str]]] = (0.0, {})
_TELEFONES_MAPA_TTL = 30.0

# Último estado válido conhecido por conta para garantir estabilidade visual
_LAST_KNOWN_ACCOUNT_CONVS: dict[int, list[dict[str, Any]]] = {}


def invalidar_cache_telefones_central() -> None:
    """Invalida o cache de telefones e nomes de clientes do SaaS."""
    global _TELEFONES_MAPA_CACHE
    _TELEFONES_MAPA_CACHE = (0.0, {})


def obter_mapa_telefones_saas(db: Session, tenant_id: Optional[Any] = None) -> dict[str, dict[str, str]]:
    """
    Constrói um dicionário rápido em memória indexado pelos últimos 8 dígitos do telefone
    para resolver o nome do contato e empresa salva no SaaS com zero overhead.
    """
    global _TELEFONES_MAPA_CACHE
    now = time.time()
    cached_time, cached_map = _TELEFONES_MAPA_CACHE
    if now - cached_time < _TELEFONES_MAPA_TTL and cached_map:
        return cached_map

    mapa: dict[str, dict[str, str]] = {}
    try:
        # 1. Carregar Clientes ativos
        q_cli = db.query(Cliente.id, Cliente.cliente, Cliente.nome_fantasia, Cliente.telefone).filter(
            or_(Cliente.status.is_(None), func.upper(Cliente.status) != "INATIVO")
        )
        if tenant_id:
            q_cli = q_cli.filter(Cliente.tenant_id == tenant_id)
        clientes = q_cli.all()

        mapa_empresas: dict[Any, str] = {}
        for c in clientes:
            empresa_nome = (c.nome_fantasia.strip() if c.nome_fantasia else None) or (c.cliente.strip() if c.cliente else "")
            if c.id:
                mapa_empresas[c.id] = empresa_nome
                mapa_empresas[str(c.id)] = empresa_nome

            if c.telefone and empresa_nome:
                for tel_part in re.split(r'[,;/]', str(c.telefone)):
                    d = re.sub(r'[^0-9]', '', tel_part)
                    if len(d) >= 8:
                        mapa[d[-8:]] = {
                            "name": empresa_nome,
                            "company": empresa_nome,
                            "display": empresa_nome
                        }

        # 2. Carregar Contatos vinculados e avulsos
        q_ct = db.query(Contato.nome, Contato.telefone, Contato.cliente_id)
        if tenant_id:
            q_ct = q_ct.filter(Contato.tenant_id == tenant_id)
        contatos = q_ct.all()

        for ct in contatos:
            if not ct.telefone or not ct.nome:
                continue
            nome_contato = ct.nome.strip()
            if not nome_contato:
                continue

            empresa = mapa_empresas.get(ct.cliente_id) or (mapa_empresas.get(str(ct.cliente_id)) if ct.cliente_id else None)
            nome_exibicao = f"{nome_contato} ({empresa})" if empresa else nome_contato

            for tel_part in re.split(r'[,;/]', str(ct.telefone)):
                d = re.sub(r'[^0-9]', '', tel_part)
                if len(d) >= 8:
                    mapa[d[-8:]] = {
                        "name": nome_contato,
                        "company": empresa or "",
                        "display": nome_exibicao
                    }

        _TELEFONES_MAPA_CACHE = (now, mapa)
    except Exception as e:
        logger.warning(f"[CENTRAL] Erro ao construir mapa de telefones do SaaS: {e}")

    return mapa


def resolver_info_por_telefone(phone: str, mapa_telefones: dict[str, Any]) -> Optional[dict[str, str]]:
    """Recupera detalhes do contato e empresa salva no SaaS usando os últimos 8 dígitos do telefone."""
    if not phone or not mapa_telefones:
        return None
    d = re.sub(r'[^0-9]', '', str(phone))
    if len(d) >= 8:
        val = mapa_telefones.get(d[-8:])
        if isinstance(val, dict):
            return val
        if isinstance(val, str):
            m = re.match(r"^(.*?)\s*\((.*?)\)$", val)
            if m:
                return {"name": m.group(1).strip(), "company": m.group(2).strip(), "display": val}
            return {"name": val, "company": "", "display": val}
    return None


def resolver_nome_por_telefone(phone: str, mapa_telefones: dict[str, Any]) -> Optional[str]:
    """Recupera o nome de exibição do contato salvo no SaaS usando os últimos 8 dígitos do telefone."""
    info = resolver_info_por_telefone(phone, mapa_telefones)
    return info.get("display") if info else None
