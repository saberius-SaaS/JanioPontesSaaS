import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    PROJECT_NAME: str = "Janio Pontes SaaS"
    SECRET_KEY: str = os.getenv("SECRET_KEY", "minha-chave-super-secreta-de-desenvolvimento")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 5  # 5 horas de sessão (expira por inatividade/segurança)
    
    # URL da API de validação do Google (se usarmos o token do lado do cliente)
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    GOOGLE_CLIENT_SECRET: str = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    
    # Chatwoot Configuration
    CHATWOOT_BASE_URL: str = os.getenv("CHATWOOT_BASE_URL", "https://chat.janiopontes.com.br")
    CHATWOOT_API_TOKEN: str = os.getenv("CHATWOOT_API_TOKEN", "") # Access token do administrador (para API)
    CHATWOOT_PLATFORM_TOKEN: str = os.getenv("CHATWOOT_PLATFORM_TOKEN", "") # Access token da Platform App (para SSO)
    CHATWOOT_ACCOUNT_ID: int = int(os.getenv("CHATWOOT_ACCOUNT_ID", "1"))
    CHATWOOT_INBOX_ID: int = int(os.getenv("CHATWOOT_INBOX_ID", "1")) # Inbox do WhatsApp ou Web
    CHATWOOT_WEB_TOKEN: str = os.getenv("CHATWOOT_WEB_TOKEN", "") # Website Token para o widget

    # Multi-Account Chatwoot Architecture (Privacy & Security Isolation)
    CHATWOOT_ACCOUNT_DIRETORIA: int = int(os.getenv("CHATWOOT_ACCOUNT_DIRETORIA", "2"))
    CHATWOOT_ACCOUNT_SOCIETARIO: int = int(os.getenv("CHATWOOT_ACCOUNT_SOCIETARIO", "3"))
    CHATWOOT_ACCOUNT_PESSOAL: int = int(os.getenv("CHATWOOT_ACCOUNT_PESSOAL", "4"))
    CHATWOOT_ACCOUNT_FISCAL: int = int(os.getenv("CHATWOOT_ACCOUNT_FISCAL", "5"))
    CHATWOOT_ACCOUNT_CONTABIL: int = int(os.getenv("CHATWOOT_ACCOUNT_CONTABIL", "6"))

    # Inboxes por Área
    CHATWOOT_INBOX_DIRETORIA: int = int(os.getenv("CHATWOOT_INBOX_DIRETORIA", "13"))
    CHATWOOT_INBOX_SOCIETARIO: int = int(os.getenv("CHATWOOT_INBOX_SOCIETARIO", "14"))
    CHATWOOT_INBOX_PESSOAL: int = int(os.getenv("CHATWOOT_INBOX_PESSOAL", "15"))
    CHATWOOT_INBOX_FISCAL: int = int(os.getenv("CHATWOOT_INBOX_FISCAL", "16"))
    CHATWOOT_INBOX_CONTABIL: int = int(os.getenv("CHATWOOT_INBOX_CONTABIL", "17"))

    @property
    def CHATWOOT_AREA_ACCOUNTS(self) -> dict:
        return {
            "DIRETORIA": self.CHATWOOT_ACCOUNT_DIRETORIA,
            "SOCIETARIO": self.CHATWOOT_ACCOUNT_SOCIETARIO,
            "PESSOAL": self.CHATWOOT_ACCOUNT_PESSOAL,
            "FISCAL": self.CHATWOOT_ACCOUNT_FISCAL,
            "CONTABIL": self.CHATWOOT_ACCOUNT_CONTABIL,
        }

    @property
    def CHATWOOT_AREA_INBOXES(self) -> dict:
        return {
            "DIRETORIA": self.CHATWOOT_INBOX_DIRETORIA,
            "SOCIETARIO": self.CHATWOOT_INBOX_SOCIETARIO,
            "PESSOAL": self.CHATWOOT_INBOX_PESSOAL,
            "FISCAL": self.CHATWOOT_INBOX_FISCAL,
            "CONTABIL": self.CHATWOOT_INBOX_CONTABIL,
        }

    @property
    def CHATWOOT_AREA_INBOX_PHONES(self) -> dict:
        return {
            "DIRETORIA": os.getenv("CHATWOOT_INBOX_PHONE_DIRETORIA", "+5534331862192"),
            "SOCIETARIO": os.getenv("CHATWOOT_INBOX_PHONE_SOCIETARIO", "+5534331862193"),
            "PESSOAL": os.getenv("CHATWOOT_INBOX_PHONE_PESSOAL", "+5534331862194"),
            "FISCAL": os.getenv("CHATWOOT_INBOX_PHONE_FISCAL", "+5534331862195"),
            "CONTABIL": os.getenv("CHATWOOT_INBOX_PHONE_CONTABIL", "+5534331862196"),
        }

    # Central de Atendimento com IA Nativa
    AI_TRIAGE_ENABLED: bool = os.getenv("AI_TRIAGE_ENABLED", "false").lower() in ("true", "1", "yes")
    AI_TRIAGE_WHITELIST_ONLY: bool = os.getenv("AI_TRIAGE_WHITELIST_ONLY", "true").lower() in ("true", "1", "yes")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
    EXPEDIENTE_INICIO: str = os.getenv("EXPEDIENTE_INICIO", "08:00")
    EXPEDIENTE_FIM: str = os.getenv("EXPEDIENTE_FIM", "17:00")
    EXPEDIENTE_MANHA_INICIO: str = os.getenv("EXPEDIENTE_MANHA_INICIO", "08:00")
    EXPEDIENTE_MANHA_FIM: str = os.getenv("EXPEDIENTE_MANHA_FIM", "12:00")
    EXPEDIENTE_TARDE_INICIO: str = os.getenv("EXPEDIENTE_TARDE_INICIO", "13:00")
    EXPEDIENTE_TARDE_FIM: str = os.getenv("EXPEDIENTE_TARDE_FIM", "17:00")
    ADMIN_PHONES_RAW: str = os.getenv("ADMIN_PHONES", "+5534999721001,+5534999301703")

    # Omie API
    OMIE_APP_KEY: str = os.getenv("OMIE_APP_KEY", "").strip()
    OMIE_APP_SECRET: str = os.getenv("OMIE_APP_SECRET", "").strip()
    OMIE_WEBHOOK_TOKEN: str = os.getenv("OMIE_WEBHOOK_TOKEN", "").strip()

    @property
    def ADMIN_PHONES_LIST(self) -> list[str]:
        if not self.ADMIN_PHONES_RAW:
            return []
        import re
        return [p.strip() for p in re.split(r'[,;|]', self.ADMIN_PHONES_RAW) if p.strip()]

settings = Settings()

