"""Middlewares globais de segurança, modo de manutenção e contexto de templates.
"""
import os
from fastapi import Request
from fastapi.responses import HTMLResponse

# Modo de Manutenção (Bloqueio de acessos)
MAINTENANCE_MODE = os.getenv("MAINTENANCE_MODE", "False").lower() in ("true", "1", "yes")


async def maintenance_middleware(request: Request, call_next):
    """Bloqueia o tráfego se o sistema estiver em modo de manutenção,

    preservando arquivos estáticos, rotas de health check e documentação.
    """
    if MAINTENANCE_MODE:
        path = request.url.path
        if not path.startswith("/static") and path not in ("/health", "/docs", "/openapi.json"):
            return HTMLResponse(
                content="""
                <!DOCTYPE html>
                <html lang="pt-BR">
                <head>
                    <meta charset="UTF-8">
                    <title>Manutenção - Janio Pontes SaaS</title>
                    <style>
                        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; text-align: center; padding: 100px 20px; background: #0f172a; color: #cbd5e1; }
                        .card { max-width: 500px; margin: 0 auto; background: #1e293b; padding: 40px; border-radius: 12px; box-shadow: 0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1); border: 1px solid #334155; }
                        h1 { color: #f8fafc; font-size: 24px; margin-bottom: 16px; }
                        p { font-size: 16px; line-height: 1.6; color: #94a3b8; }
                        .badge { display: inline-block; background: #b91c1c; color: #fef2f2; padding: 4px 8px; border-radius: 9999px; font-size: 12px; font-weight: bold; margin-bottom: 20px; text-transform: uppercase; }
                    </style>
                </head>
                <body>
                    <div class="card">
                        <div class="badge">Manutenção</div>
                        <h1>Atualização do Sistema</h1>
                        <p>Estamos realizando melhorias e saneamento de banco de dados com segurança. Voltamos em instantes!</p>
                    </div>
                </body>
                </html>
                """,
                status_code=503
            )
    return await call_next(request)


async def add_global_template_context_and_security(request: Request, call_next):
    """Injeta variáveis de ambiente no request.state e adiciona headers HTTP de segurança."""
    from app.core.config import settings
    # Contexto para o template
    request.state.chatwoot_token = settings.CHATWOOT_WEB_TOKEN
    request.state.chatwoot_base_url = settings.CHATWOOT_BASE_URL
    
    response = await call_next(request)
    
    # Headers de Segurança (9.5.4)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    
    return response


def setup_middlewares(app):
    """Registra todos os middlewares da aplicação na ordem correta."""
    app.middleware("http")(maintenance_middleware)
    app.middleware("http")(add_global_template_context_and_security)
