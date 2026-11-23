"""
Regras, Validações e Parsers do Serviço de Sanitização de Conversas
Central de Atendimento - Janio Pontes Contabilidade
"""
import re
from typing import Optional, Dict, Any
from app.core.config import settings


def is_admin_user(user: Any) -> bool:
    """
    Verifica se o objeto de usuário autenticado no SaaS possui privilégios de Administrador.
    """
    if not user:
        return False
    
    # Campo tipo ou role
    user_tipo = getattr(user, "tipo", None) or (user.get("tipo") if isinstance(user, dict) else None)
    if user_tipo and str(user_tipo).upper() in ("ADMIN", "ADMINISTRADOR", "SUPERADMIN"):
        return True
        
    is_admin = getattr(user, "is_admin", None) or (user.get("is_admin") if isinstance(user, dict) else None)
    if bool(is_admin):
        return True

    return False


def is_admin_email(email: Optional[str]) -> bool:
    """
    Verifica se um endereço de e-mail pertence aos administradores cadastrados/configurados no SaaS.
    """
    if not email:
        return False
    email_clean = email.strip().lower()
    
    # E-mails de administradores conhecidos do sistema
    admin_emails = {
        "janiopontes@janiopontes.com.br",
        "contato@janiopontes.com.br",
        "adm@janiopontes.com.br"
    }
    
    return email_clean in admin_emails or email_clean.endswith("@janiopontes.com.br")


def parse_sanitizar_command(content: Optional[str]) -> Optional[Dict[str, Any]]:
    """
    Analisa se o conteúdo de uma mensagem ou nota privada corresponde ao comando '!sanitizar'.
    Aceita sintaxes como:
    - !sanitizar
    - !sanitizar force
    - /sanitizar
    
    Retorna um dicionário com os parâmetros parsed ou None se não for comando.
    """
    if not content:
        return None
        
    texto = content.strip().lower()
    if not (texto.startswith("!sanitizar") or texto.startswith("/sanitizar")):
        return None
        
    partes = texto.split()
    cmd = partes[0]
    args = partes[1:] if len(partes) > 1 else []
    
    return {
        "command": cmd,
        "is_force": "force" in args,
        "raw_args": args
    }
