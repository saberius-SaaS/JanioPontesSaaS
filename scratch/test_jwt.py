import os
from datetime import timedelta
from dotenv import load_dotenv
load_dotenv()

from app.core.timezone import agora_br
from app.core.config import settings
from jose import jwt

expires = timedelta(days=30)
expire = agora_br() + expires

token_data = {
    "exp": expire,
    "cliente": "Test Cliente",
    "cliente_id": "some-uuid",
    "tenant_id": "some-tenant-uuid",
    "email_usuario": "test@test.com"
}

try:
    print("Tentando codificar token com datetime...")
    token = jwt.encode(token_data, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    print("Sucesso! Token gerado:", token)
except Exception as e:
    print("ERRO ao codificar token:", type(e), e)
