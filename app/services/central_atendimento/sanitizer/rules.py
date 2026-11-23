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
    
    # Campo nivel (oficial do modelo Usuario: 'ADMIN', 'MASTER')
    user_nivel = getattr(user, "nivel", None) or (user.get("nivel") if isinstance(user, dict) else None)
    if user_nivel and str(user_nivel).upper() in ("ADMIN", "MASTER", "SUPERADMIN"):
        return True

    # Compatibilidade com tipo ou role
    user_tipo = getattr(user, "tipo", None) or (user.get("tipo") if isinstance(user, dict) else None)
    if user_tipo and str(user_tipo).upper() in ("ADMIN", "MASTER", "ADMINISTRADOR", "SUPERADMIN"):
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
        
    GATILHOS_CMD_SANITIZAR = (
        "!sanitizar", "/sanitizar", "#sanitizar",
        "!sanitize", "/sanitize", "#sanitize"
    )

    texto = content.strip().lower()
    if not any(texto.startswith(g) for g in GATILHOS_CMD_SANITIZAR):
        return None
        
    partes = texto.split()
    cmd = partes[0]
    args = partes[1:] if len(partes) > 1 else []
    
    target_area = None
    args_sem_area = []
    for arg in args:
        if arg.startswith("#"):
            target_area = arg.replace("#", "").upper().strip()
        elif arg != "force":
            args_sem_area.append(arg)

    # Extrai todos os dígitos dos argumentos restantes como telefone
    target_phone = None
    if args_sem_area:
        resto_digits = "".join(filter(str.isdigit, " ".join(args_sem_area)))
        if len(resto_digits) >= 8:
            target_phone = resto_digits

    return {
        "command": cmd,
        "is_force": "force" in args,
        "target_phone": target_phone,
        "target_area": target_area,
        "raw_args": args
    }
