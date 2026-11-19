"""
Integração com Google Cloud Storage (GCS).
Responsável pelo upload e gerenciamento de permissões dos documentos dos clientes.

O bucket usa Uniform Bucket-Level Access + Public Access Prevention (enforced),
portanto não é possível usar make_public() nem ACLs por objeto.
A estratégia de acesso é via Signed URLs com validade de 7 dias.
"""
import os
import uuid
import logging
import datetime
from fastapi import UploadFile
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# Variável de ambiente que controla se usamos o mock ou a API real
STORAGE_MODE = os.getenv("STORAGE_MODE", "mock")  # "mock" ou "production"
GCS_BUCKET_NAME = os.getenv("GCS_BUCKET_NAME", "jpsaas-arquivos-producao")
CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "/secrets/credentials.json" if os.path.exists("/secrets/credentials.json") else "credentials.json")
SIGNED_URL_EXPIRATION_DAYS = int(os.getenv("SIGNED_URL_EXPIRATION_DAYS", "7"))

class StorageService:
    def __init__(self):
        self._client = None
        self._credentials = None

    def _get_client(self):
        """Inicializa o client do GCS."""
        if self._client:
            return self._client
            
        from google.cloud import storage
        from google.oauth2 import service_account
        import json
        
        gcp_creds_env = os.getenv("JPSAAS_GCP_CREDENTIALS")
        if gcp_creds_env:
            try:
                creds_dict = json.loads(gcp_creds_env)
                self._credentials = service_account.Credentials.from_service_account_info(creds_dict)
                self._client = storage.Client(credentials=self._credentials)
                return self._client
            except Exception as e:
                logger.error(f"[GCS] Erro ao carregar credenciais da variavel de ambiente: {e}")
        
        if os.path.exists(CREDENTIALS_FILE):
            self._credentials = service_account.Credentials.from_service_account_file(CREDENTIALS_FILE)
            self._client = storage.Client(credentials=self._credentials)
        else:
            # Fallback para credenciais padrão do ambiente GCP
            self._client = storage.Client()
            
        return self._client

    def _generate_signed_url(self, blob) -> str:
        """
        Gera uma Signed URL com validade configurável (padrão: 7 dias).
        Funciona mesmo com Uniform Bucket-Level Access e Public Access Prevention habilitados.
        """
        try:
            # Usa datetime absoluto com timezone explícito para evitar problemas de fuso horário local
            expiration = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=SIGNED_URL_EXPIRATION_DAYS)
            
            # Se temos credenciais de Service Account, usa diretamente
            if self._credentials:
                url = blob.generate_signed_url(
                    version="v4",
                    expiration=expiration,
                    method="GET",
                    credentials=self._credentials
                )
            else:
                # Em ambiente Cloud Run sem arquivo de credenciais,
                # usa as credenciais padrão do compute engine
                url = blob.generate_signed_url(
                    version="v4",
                    expiration=expiration,
                    method="GET"
                )
            return url
        except Exception as e:
            logger.error(f"[GCS] Falha ao gerar Signed URL: {str(e)}")
            # Fallback: retorna URL pública padrão (provavelmente dará 403)
            return blob.public_url

    def refresh_signed_url(self, old_url: str) -> str:
        """
        Dada uma URL antiga (provavelmente expirada) do GCS, extrai o nome do blob
        e gera uma nova Signed URL válida.
        """
        if "storage.googleapis.com" not in old_url:
            return old_url

        try:
            from urllib.parse import urlparse, unquote
            parsed = urlparse(old_url)
            path = parsed.path
            
            bucket_prefix = f"/{GCS_BUCKET_NAME}/"
            if path.startswith(bucket_prefix):
                blob_name = path[len(bucket_prefix):]
            elif parsed.netloc == f"{GCS_BUCKET_NAME}.storage.googleapis.com":
                blob_name = path.lstrip('/')
            else:
                return old_url
                
            blob_name = unquote(blob_name)
            
            client = self._get_client()
            bucket = client.bucket(GCS_BUCKET_NAME)
            blob = bucket.blob(blob_name)
            
            return self._generate_signed_url(blob)
            
        except Exception as e:
            logger.error(f"[GCS ERRO] Falha ao atualizar Signed URL: {str(e)}")
            return old_url

    def download_file_bytes(self, url_or_path: str):
        """
        Baixa o conteúdo em bytes de um arquivo diretamente do GCS via client nativo,
        evitando latência de chamadas HTTP externas e contornando URLs assinadas expiradas.
        """
        if not url_or_path:
            return None

        try:
            from urllib.parse import urlparse, unquote
            blob_name = url_or_path

            if "storage.googleapis.com" in url_or_path:
                parsed = urlparse(url_or_path)
                path = parsed.path
                bucket_prefix = f"/{GCS_BUCKET_NAME}/"
                if path.startswith(bucket_prefix):
                    blob_name = path[len(bucket_prefix):]
                elif parsed.netloc == f"{GCS_BUCKET_NAME}.storage.googleapis.com":
                    blob_name = path.lstrip('/')
                else:
                    parts = path.lstrip("/").split("/", 1)
                    if len(parts) > 1:
                        blob_name = parts[1]

            blob_name = unquote(blob_name)
            client = self._get_client()
            bucket = client.bucket(GCS_BUCKET_NAME)
            blob = bucket.blob(blob_name)
            return blob.download_as_bytes()
        except Exception as e:
            logger.error(f"[GCS ERRO] Falha ao baixar bytes do arquivo {url_or_path}: {e}")
            return None

    async def upload_file(self, file: UploadFile, cliente_nome: str = "Geral") -> str:
        """
        Recebe um arquivo do FastAPI e faz o upload para o Google Cloud Storage.
        Retorna uma Signed URL com validade de 7 dias para acesso ao documento.
        """
        logger.warning(f"[DEBUG STORAGE] STORAGE_MODE={STORAGE_MODE}, BUCKET={GCS_BUCKET_NAME}, CREDS_FILE={CREDENTIALS_FILE}, filename={file.filename}, content_type={file.content_type}")
        
        if STORAGE_MODE == "mock":
            fake_id = str(uuid.uuid4())[:8]
            fake_url = f"https://storage.googleapis.com/mock-bucket/mock_{fake_id}_{file.filename}"
            logger.info(f"[MOCK GCS] Upload simulado: {file.filename} → {fake_url}")
            print(f"[MOCK GCS] Upload simulado: {file.filename} → {fake_url}")
            return fake_url

        try:
            client = self._get_client()
            bucket = client.bucket(GCS_BUCKET_NAME)
            
            # Limpar nome do cliente e nome do arquivo para usar como pasta e objeto seguros
            import re
            safe_cliente = "".join(c if c.isalnum() else "_" for c in cliente_nome)
            safe_filename = re.sub(r'[^a-zA-Z0-9_.-]', '_', file.filename)
            file_path = f"{safe_cliente}/{uuid.uuid4().hex[:8]}_{safe_filename}"
            
            blob = bucket.blob(file_path)
            
            content = await file.read()
            blob.upload_from_string(content, content_type=file.content_type)
            
            # Gera Signed URL (acesso temporário seguro, sem necessidade de tornar público)
            web_link = self._generate_signed_url(blob)
            
            logger.info(f"[GCS] Upload real: {file.filename} → Signed URL gerada (expira em {SIGNED_URL_EXPIRATION_DAYS} dias)")
            return web_link

        except Exception as e:
            logger.error(f"[GCS ERRO] Upload falhou: {file.filename} | Erro: {str(e)}")
            return f"ERRO: Upload falhou - {str(e)}"

    async def upload_bytes(self, content: bytes, filename: str, content_type: str = "application/pdf", cliente_nome: str = "Geral") -> str:
        """Faz upload de bytes diretamente para o Google Cloud Storage e retorna Signed URL."""
        if STORAGE_MODE == "mock":
            fake_id = str(uuid.uuid4())[:8]
            fake_url = f"https://storage.googleapis.com/mock-bucket/mock_{fake_id}_{filename}"
            logger.info(f"[MOCK GCS] Upload bytes simulado: {filename} → {fake_url}")
            return fake_url

        try:
            client = self._get_client()
            bucket = client.bucket(GCS_BUCKET_NAME)
            import re
            safe_cliente = "".join(c if c.isalnum() else "_" for c in cliente_nome)
            safe_filename = re.sub(r'[^a-zA-Z0-9_.-]', '_', filename)
            file_path = f"{safe_cliente}/{uuid.uuid4().hex[:8]}_{safe_filename}"
            blob = bucket.blob(file_path)
            blob.upload_from_string(content, content_type=content_type)
            web_link = self._generate_signed_url(blob)
            logger.info(f"[GCS] Upload bytes real: {filename} → Signed URL gerada")
            return web_link
        except Exception as e:
            logger.error(f"[GCS ERRO] Upload bytes falhou: {filename} | Erro: {str(e)}")
            return f"ERRO: Upload falhou - {str(e)}"

storage_service = StorageService()

