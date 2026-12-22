"""
Módulo de Autenticação — Janio Pontes SaaS
Fluxo: Google Identity Services (One Tap) → validação backend → JWT em cookie seguro.
Fallback: OAuth 2.0 Authorization Code Flow (redirect) para navegadores mobile.
"""
from datetime import timedelta
import hmac
import secrets
import urllib.parse

from fastapi import APIRouter, Depends, HTTPException, Request, Form, status
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import text
from google.oauth2 import id_token
from google.auth.transport import urllib3 as google_urllib3
import urllib3
import httpx

from app import models
from app.core.config import settings
from app.database import get_db

router = APIRouter()

# Setup urllib3 pool manager for Google token verification
_http = urllib3.PoolManager()
google_request = google_urllib3.Request(_http)

GOOGLE_CLIENT_ID = settings.GOOGLE_CLIENT_ID
GOOGLE_CLIENT_SECRET = settings.GOOGLE_CLIENT_SECRET
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_SCOPES = "openid email profile"


from app.core.limiter import limiter

# ─────────────────────────────────────────────
# GET /login — Tela de login com Google OAuth
# ─────────────────────────────────────────────
@router.get("/login", response_class=HTMLResponse)
@limiter.limit("60/minute")
def login_page(request: Request):
    html_content = f"""
    <!DOCTYPE html>
    <html lang="pt-BR">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Login — Janio Pontes SaaS</title>
        <script src="https://cdn.tailwindcss.com"></script>
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
        <style>
            body {{ font-family: 'Inter', sans-serif; }}
            .gradient-bg {{
                background: linear-gradient(135deg, #0F172A 0%, #1e293b 50%, #0F172A 100%);
            }}
            .glass-card {{
                background: rgba(255,255,255,0.97);
                backdrop-filter: blur(20px);
                border: 1px solid rgba(255,255,255,0.2);
            }}
            .logo-glow {{
                filter: drop-shadow(0 0 20px rgba(99,102,241,0.4));
            }}
        </style>
    </head>
    <body class="gradient-bg min-h-screen flex items-center justify-center p-4">

        <div class="absolute inset-0 overflow-hidden pointer-events-none">
            <div class="absolute top-1/4 right-1/4 w-64 h-64 bg-indigo-500 rounded-full opacity-5 blur-3xl"></div>
            <div class="absolute bottom-1/3 left-1/4 w-96 h-96 bg-purple-500 rounded-full opacity-5 blur-3xl"></div>
        </div>

        <div class="glass-card rounded-2xl shadow-2xl p-10 w-full max-w-md relative z-10">

            <div class="text-center mb-8">
                <div class="inline-flex items-center justify-center mb-4">
                    <img src="/static/logo.jpg" class="h-24 w-auto object-contain drop-shadow-xl rounded-lg logo-glow" alt="Jânio Pontes Logo">
                </div>
                <h1 class="text-2xl font-extrabold text-gray-900 tracking-tight">Janio Pontes SaaS</h1>
                <p class="text-gray-500 text-sm mt-1">Plataforma de Gestão Contábil</p>
            </div>

            <div class="border-t border-gray-100 my-6"></div>

            <p class="text-center text-sm text-gray-500 mb-6">
                Acesse com a sua conta Google corporativa
            </p>

            <div id="g_id_onload"
                data-client_id="{GOOGLE_CLIENT_ID}"
                data-callback="handleGoogleSignIn"
                data-auto_prompt="true"
                data-use_fedcm_for_prompt="true">
            </div>

            <!-- Botão Nativo OAuth 2.0 Redirect (À prova de bloqueios) -->
            <div class="mt-4">
                <a href="/auth/google"
                   class="flex items-center justify-center gap-3 w-full px-6 py-3 border border-gray-300 rounded-lg bg-white hover:bg-gray-50 transition-colors text-sm font-medium text-gray-700 shadow-sm">
                    <svg width="20" height="20" viewBox="0 0 48 48"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/><path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg>
                    Entrar com conta corporativa Google
                </a>
            </div>

            <div id="error-msg" class="hidden mt-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm text-center"></div>
            <div id="loading-msg" class="hidden mt-4 p-3 bg-indigo-50 border border-indigo-200 rounded-lg text-indigo-700 text-sm text-center">
                ⏳ Verificando credenciais...
            </div>

            <div class="mt-8 pt-6 border-t border-gray-100 text-center">
                <p class="text-xs text-gray-400">
                    Acesso restrito a usuários autorizados.<br>
                    Em caso de dificuldades, contate o administrador.
                </p>
            </div>
        </div>

        <script src="https://accounts.google.com/gsi/client" async defer></script>
        <script>
            async function handleGoogleSignIn(response) {{
                document.getElementById('error-msg').classList.add('hidden');
                document.getElementById('loading-msg').classList.remove('hidden');
                try {{
                    const res = await fetch('/google', {{
                        method: 'POST',
                        headers: {{ 'Content-Type': 'application/x-www-form-urlencoded' }},
                        body: 'credential=' + encodeURIComponent(response.credential),
                        redirect: 'manual'
                    }});
                    if (res.ok || res.type === 'opaqueredirect' || res.status === 0) {{
                        window.location.href = '/';
                        return;
                    }} else {{
                        const data = await res.json().catch(() => ({{detail: 'Erro desconhecido'}}));
                        document.getElementById('loading-msg').classList.add('hidden');
                        document.getElementById('error-msg').textContent = '❌ ' + (data.detail || 'Acesso negado.');
                        document.getElementById('error-msg').classList.remove('hidden');
                    }}
                }} catch (e) {{
                    document.getElementById('loading-msg').classList.add('hidden');
                    document.getElementById('error-msg').textContent = '❌ Erro de conexão. Tente novamente.';
                    document.getElementById('error-msg').classList.remove('hidden');
                }}
            }}

            // Habilita auto-login silencioso via GIS One Tap (sem afetar o botão principal)
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


# ─────────────────────────────────────────────
# POST /google — Valida token Google, gera cookie de sessão
# ─────────────────────────────────────────────
@router.post("/google")
@limiter.limit("5/minute")
def login_google_oauth(
    request: Request,
    credential: str = Form(...),
    db: Session = Depends(get_db)
):
    """
    Recebe o ID Token do Google Identity Services.
    Valida com o Google, busca o usuário no banco e define o cookie de sessão JWT.
    """
    try:
        idinfo = id_token.verify_oauth2_token(credential, google_request, GOOGLE_CLIENT_ID)
        email = idinfo.get("email")
        if not email or not idinfo.get("email_verified"):
            raise HTTPException(status_code=400, detail="E-mail não verificado pelo Google.")
            
        if not email.endswith("@janiopontes.com.br"):
            raise HTTPException(
                status_code=403, 
                detail="Acesso negado: Apenas e-mails corporativos @janiopontes.com.br são permitidos."
            )

        # Bypass RLS para encontrar o usuário pelo e-mail (tenant ainda desconhecido)
        try:
            db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        except Exception:
            pass
        user = db.query(models.Usuario).filter(models.Usuario.email == email).first()

        if not user:
            raise HTTPException(
                status_code=403,
                detail=f"Acesso negado: '{email}' não está registrado no sistema."
            )
        if not user.ativo:
            raise HTTPException(status_code=400, detail="Usuário inativo. Contate o administrador.")

        # Preserva sessão do Portal do Cliente caso já exista no mesmo navegador
        token_atual = request.cookies.get("__session")
        cliente = None
        portal_tenant = None
        portal_cliente_id = None
        portal_email = None
        portal_magic = None
        if token_atual:
            try:
                from jose import jwt
                payload = jwt.decode(token_atual, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
                cliente = payload.get("cliente")
                portal_tenant = payload.get("tenant_id")
                portal_cliente_id = payload.get("cliente_id")
                portal_email = payload.get("email_usuario")
                portal_magic = payload.get("magic_link")
            except Exception:
                pass

        access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        
        # Gera o payload fundido (Admin + Cliente)
        from datetime import datetime as dt_class, timezone as tz
        expire = dt_class.now(tz.utc) + access_token_expires
        token_data = {"exp": expire, "sub": str(user.id)}
        if cliente and portal_tenant:
            token_data["cliente"] = cliente
            token_data["tenant_id"] = portal_tenant
            if portal_cliente_id:
                token_data["cliente_id"] = portal_cliente_id
            if portal_email:
                token_data["email_usuario"] = portal_email
            if portal_magic is not None:
                token_data["magic_link"] = portal_magic
            
        from jose import jwt
        token = jwt.encode(token_data, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

        response = JSONResponse(content={"ok": True, "message": "Login realizado com sucesso."})
        response.set_cookie(
            key="__session",
            value=token,
            httponly=True,
            max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            samesite="lax",
            secure=True
        )
        return response

    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(status_code=401, detail="Token do Google inválido ou expirado.")


# ─────────────────────────────────────────────
# GET /auth/google — Redirect OAuth 2.0 Authorization Code Flow
# Fallback para navegadores mobile que bloqueiam GIS One Tap
# ─────────────────────────────────────────────
@router.get("/auth/google")
@limiter.limit("10/minute")
def auth_google_redirect(request: Request):
    # Força a URL de produção se não for localhost
    host = request.url.hostname or ""
    if "localhost" in host or "127.0.0.1" in host:
        redirect_uri = str(request.base_url).rstrip("/") + "/auth/google/callback"
    else:
        redirect_uri = "https://app.janiopontes.com.br/auth/google/callback"
        
    from datetime import datetime as dt_class, timezone as tz
    from jose import jwt

    state = jwt.encode(
        {
            "purpose": "oauth_state",
            "nonce": secrets.token_urlsafe(16),
            "exp": dt_class.now(tz.utc) + timedelta(minutes=10),
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    params = urllib.parse.urlencode({
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "access_type": "online",
        "state": state,
        "prompt": "select_account",
        "hd": "janiopontes.com.br",
    })
    return RedirectResponse(url=f"{GOOGLE_AUTH_URL}?{params}", status_code=302)


# ─────────────────────────────────────────────
# GET /auth/google/callback — Troca authorization code → ID token → sessão
# ─────────────────────────────────────────────
@router.get("/auth/google/callback")
@limiter.limit("10/minute")
def auth_google_callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
    db: Session = Depends(get_db)
):
    if error:
        return RedirectResponse(url="/login", status_code=302)

    if not code:
        raise HTTPException(status_code=400, detail="Código de autorização ausente.")

    # SEC-014: Validação anti-CSRF stateless do parâmetro state (JWT assinado).
    # Evita dependência do cookie oauth_state, que o Firebase Hosting remove (só preserva __session).
    from jose import jwt, JWTError

    if not state:
        raise HTTPException(status_code=400, detail="Estado OAuth inválido ou expirado.")
    try:
        state_payload = jwt.decode(state, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if state_payload.get("purpose") != "oauth_state":
            raise HTTPException(status_code=400, detail="Estado OAuth inválido ou expirado.")
    except JWTError:
        raise HTTPException(status_code=400, detail="Estado OAuth inválido ou expirado.")

    # Mesma lógica do redirect
    host = request.url.hostname or ""
    if "localhost" in host or "127.0.0.1" in host:
        redirect_uri = str(request.base_url).rstrip("/") + "/auth/google/callback"
    else:
        redirect_uri = "https://app.janiopontes.com.br/auth/google/callback"

    # Troca authorization code por tokens
    try:
        with httpx.Client(timeout=10) as async_client:
            token_resp = async_client.post(GOOGLE_TOKEN_URL, data={
                "code": code,
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            })
            token_resp.raise_for_status()
            token_data = token_resp.json()
    except httpx.HTTPStatusError as exc:
        print(f"Google Token Error: {exc.response.text}", flush=True)
        if "invalid_grant" in exc.response.text:
            # Código já utilizado (ex: F5 / Voltar no navegador) ou expirado
            if request.cookies.get("__session"):
                return RedirectResponse(url="/", status_code=302)
            return RedirectResponse(url="/login", status_code=302)
        raise HTTPException(status_code=502, detail=f"Erro do Google: {exc.response.text}")
    except Exception as e:
        print(f"Google Token Request Exception: {e}", flush=True)
        raise HTTPException(status_code=502, detail=f"Erro ao comunicar com o Google: {str(e)}")

    id_token_str = token_data.get("id_token")
    if not id_token_str:
        raise HTTPException(status_code=502, detail="Google não retornou token de identidade.")

    # Valida o ID token
    try:
        idinfo = id_token.verify_oauth2_token(id_token_str, google_request, GOOGLE_CLIENT_ID)
    except ValueError:
        raise HTTPException(status_code=401, detail="Token do Google inválido ou expirado.")

    email = idinfo.get("email")
    if not email or not idinfo.get("email_verified"):
        raise HTTPException(status_code=400, detail="E-mail não verificado pelo Google.")

    if not email.endswith("@janiopontes.com.br"):
        raise HTTPException(status_code=403, detail="Acesso negado: Apenas e-mails @janiopontes.com.br.")

    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass
    user = db.query(models.Usuario).filter(models.Usuario.email == email).first()

    if not user:
        raise HTTPException(status_code=403, detail=f"'{email}' não está registrado no sistema.")
    if not user.ativo:
        raise HTTPException(status_code=400, detail="Usuário inativo. Contate o administrador.")

    # Gera JWT de sessão (mesma lógica do fluxo GIS)
    from datetime import datetime as dt_class, timezone as tz
    from jose import jwt
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    expire = dt_class.now(tz.utc) + access_token_expires
    token_payload = {"exp": expire, "sub": str(user.id)}
    token = jwt.encode(token_payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    response = RedirectResponse(url="/", status_code=302)
    response.set_cookie(
        key="__session",
        value=token,
        httponly=True,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        samesite="lax",
        secure=True
    )
    return response


# ─────────────────────────────────────────────
# GET /logout — Limpa o cookie de sessão
# ─────────────────────────────────────────────
@router.get("/logout")
def logout():
    response = RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    response.delete_cookie(key="__session")
    return response
