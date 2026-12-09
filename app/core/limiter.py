from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address


def get_real_client_ip(request: Request) -> str:
    """Extrai o IP real do cliente atrás de proxy/Cloud Run (X-Forwarded-For) com fallback local."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        ip = forwarded.split(",")[0].strip()
        if ip:
            return ip
    return get_remote_address(request)


limiter = Limiter(key_func=get_real_client_ip)
