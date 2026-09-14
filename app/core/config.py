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
    CHATWOOT_ACCOUNT_DIRETORIA: int = int(os.getenv("CHATWOOT_ACCOUNT_DIRETORIA", "1"))
    CHATWOOT_ACCOUNT_SOCIETARIO: int = int(os.getenv("CHATWOOT_ACCOUNT_SOCIETARIO", "2"))
    CHATWOOT_ACCOUNT_PESSOAL: int = int(os.getenv("CHATWOOT_ACCOUNT_PESSOAL", "3"))
    CHATWOOT_ACCOUNT_FISCAL: int = int(os.getenv("CHATWOOT_ACCOUNT_FISCAL", "4"))
    CHATWOOT_ACCOUNT_CONTABIL: int = int(os.getenv("CHATWOOT_ACCOUNT_CONTABIL", "5"))

    # Inboxes por Área
    CHATWOOT_INBOX_DIRETORIA: int = int(os.getenv("CHATWOOT_INBOX_DIRETORIA", "1"))
    CHATWOOT_INBOX_SOCIETARIO: int = int(os.getenv("CHATWOOT_INBOX_SOCIETARIO", "1"))
    CHATWOOT_INBOX_PESSOAL: int = int(os.getenv("CHATWOOT_INBOX_PESSOAL", "1"))
    CHATWOOT_INBOX_FISCAL: int = int(os.getenv("CHATWOOT_INBOX_FISCAL", "1"))
    CHATWOOT_INBOX_CONTABIL: int = int(os.getenv("CHATWOOT_INBOX_CONTABIL", "1"))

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

settings = Settings()

