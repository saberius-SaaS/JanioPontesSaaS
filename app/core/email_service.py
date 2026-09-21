"""
Integração de E-mail via Gmail API (Workspace)
Substitui a antiga classe EmailService.js do GAS.

Utiliza Service Account com delegação de domínio para enviar e-mails
em nome de um usuário do Google Workspace (ex: sistema@janiopontes.com.br).
"""
import os
import base64
import logging
from email.message import EmailMessage

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# Variável de ambiente que controla se usamos o mock ou a API real
EMAIL_MODE = os.getenv("EMAIL_MODE", "intercept")  # "mock", "intercept" ou "production"
EMAIL_INTERCEPT_ADDRESS = os.getenv("EMAIL_INTERCEPT_ADDRESS", "janiopontes@janiopontes.com.br")
GMAIL_DELEGATED_USER = os.getenv("GMAIL_DELEGATED_USER", "janiopontes@janiopontes.com.br")
GMAIL_SENDER_ADDRESS = os.getenv("GMAIL_SENDER_ADDRESS", GMAIL_DELEGATED_USER)
CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "/secrets/credentials.json" if os.path.exists("/secrets/credentials.json") else "credentials.json")


class EmailService:
    def __init__(self):
        self.scopes = ['https://www.googleapis.com/auth/gmail.send']
        self._service = None

    def _get_service(self):
        """Inicializa o serviço Gmail API com Service Account + delegação."""
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        credentials = service_account.Credentials.from_service_account_file(
            CREDENTIALS_FILE, scopes=self.scopes
        )
        # Delegação de domínio: a Service Account "se passa" pelo usuário do Workspace
        delegated_credentials = credentials.with_subject(GMAIL_DELEGATED_USER)
        # Cria uma nova instância a cada chamada para garantir thread-safety em chamadas async
        return build('gmail', 'v1', credentials=delegated_credentials)

    def _build_message(self, para: str, assunto: str, corpo_html: str, anexos: list = None, imagens_inline: list = None, reply_to: str = None) -> dict:
        """Monta o objeto EmailMessage codificado em base64 para a Gmail API."""
        message = EmailMessage()
        message['To'] = para
        message['From'] = f"Janio Pontes <{GMAIL_SENDER_ADDRESS}>"
        message['Subject'] = assunto
        if reply_to:
            message['Reply-To'] = reply_to

        message.set_content("Por favor, ative a visualização em HTML para ler esta mensagem.")
        message.add_alternative(corpo_html, subtype='html')

        if imagens_inline:
            html_part = message.get_payload()[1]
            html_part.make_related()
            for img in imagens_inline:
                mt, st = img['mimetype'].split('/', 1)
                html_part.add_related(img['content'], maintype=mt, subtype=st, cid=img['cid'])

        if anexos:
            for arq in anexos:
                mimetype = arq.get('mimetype', 'application/octet-stream')
                if '/' in mimetype:
                    maintype, subtype = mimetype.split('/', 1)
                else:
                    maintype, subtype = 'application', 'octet-stream'
                message.add_attachment(arq['content'], maintype=maintype, subtype=subtype, filename=arq['filename'])

        encoded = base64.urlsafe_b64encode(message.as_bytes()).decode()
        return {'raw': encoded}

    async def enviar_email(self, para: str, assunto: str, corpo_html: str, anexos: list = None, imagens_inline: list = None, reply_to: str = None) -> bool:
        """
        Envia um e-mail.
        Em modo 'mock', apenas loga no console.
        Em modo 'intercept', envia o e-mail real via API, mas substitui o destinatário para avaliação segura.
        Em modo 'production', usa a Gmail API de verdade enviando para o cliente real.
        """
        if EMAIL_MODE == "mock" or os.getenv("TESTING") == "true":
            logger.info(f"[MOCK EMAIL] Para: {para} | Assunto: {assunto} | Reply-To: {reply_to}")
            print(f"[MOCK EMAIL] Para: {para} | Assunto: {assunto} | Reply-To: {reply_to}")
            return True
            
        destino_final = para
        if EMAIL_MODE == "intercept":
            assunto = f"[INTERCEPTADO de {para}] {assunto}"
            destino_final = EMAIL_INTERCEPT_ADDRESS
            corpo_html = f"<div style='background-color:#fff3cd; padding:10px; border:1px solid #ffe69c; color:#664d03; margin-bottom:20px; border-radius:5px;'><strong>Modo de Interceptação de Teste (Homologação)</strong><br>Este e-mail seria enviado originalmente para: <b>{para}</b><br>Reply-To configurado: <b>{reply_to}</b></div>" + corpo_html

        try:
            service = self._get_service()
            body = self._build_message(destino_final, assunto, corpo_html, anexos, imagens_inline, reply_to)
            service.users().messages().send(userId='me', body=body).execute()
            logger.info(f"[EMAIL ENVIADO] Para: {destino_final} | Assunto: {assunto} | Reply-To: {reply_to} | Anexos: {len(anexos) if anexos else 0}")
            return True
        except Exception as e:
            logger.error(f"[EMAIL ERRO] Para: {para} | Erro: {str(e)}")
            return False


email_service = EmailService()
