from datetime import datetime, date, timezone, timedelta
from typing import Optional, Union

# Fuso horário de Brasília (UTC-3 fixo, sem horário de verão)
BRT = timezone(timedelta(hours=-3), name="America/Sao_Paulo")

def agora_br() -> datetime:
    """Retorna o datetime atual no fuso horário de Brasília."""
    return datetime.now(BRT)

def hoje_br() -> date:
    """Retorna a data atual no fuso horário de Brasília."""
    return datetime.now(BRT).date()

def para_brasilia(dt: Optional[Union[datetime, str]]) -> Optional[datetime]:
    """
    Garante a conversão para o fuso horário de Brasília (BRT, UTC-3).
    - Se for None, retorna None.
    - Se for string ISO, faz o parse.
    - Se for naive (sem tzinfo), assume UTC (padrão Cloud Run / PostgreSQL) e converte para BRT.
    - Se já possuir tzinfo, converte via astimezone(BRT).
    """
    if dt is None:
        return None
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt)
        except Exception:
            return None
    if not isinstance(dt, datetime):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(BRT)

def formatar_brasilia(dt: Optional[Union[datetime, str]], fmt: str = "%d/%m/%Y %H:%M") -> str:
    """Converte para horário de Brasília e formata como string. Retorna '-' se nulo."""
    if dt is None:
        return "-"
    dt_br = para_brasilia(dt)
    if not dt_br:
        return "-"
    return dt_br.strftime(fmt)

