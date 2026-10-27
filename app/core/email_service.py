"""
Integração de E-mail via Gmail API (Workspace)
Substitui a antiga classe EmailService.js do GAS.

Utiliza Service Account com delegação de domínio para enviar e-mails
em nome de um usuário do Google Workspace (ex: sistema@janiopontes.com.br).
"""
import os
import asyncio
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
            def _send_sync():
                service = self._get_service()
                body = self._build_message(destino_final, assunto, corpo_html, anexos, imagens_inline, reply_to)
                return service.users().messages().send(userId='me', body=body).execute()

            await asyncio.to_thread(_send_sync)
            logger.info(f"[EMAIL ENVIADO] Para: {destino_final} | Assunto: {assunto} | Reply-To: {reply_to} | Anexos: {len(anexos) if anexos else 0}")
            return True
        except Exception as e:
            logger.error(f"[EMAIL ERRO] Para: {para} | Erro: {str(e)}")
            return False

    async def enviar_notificacao_processo_interno(
        self,
        para_email: str,
        para_nome: str,
        remetente_nome: str,
        codigo_processo: str,
        titulo_processo: str,
        area: str,
        descricao: str,
        tipo_evento: str = "novo",  # "novo" ou "tramite"
        prazo_etapa: str = None,
        data_limite: str = None,
        link_acesso: str = None
    ) -> bool:
        """
        Envia e-mail padronizado de notificação para o usuário responsável/recebedor de um Processo Interno.
        """
        if not para_email:
            return False

        if tipo_evento == "novo":
            assunto = f"Novo Processo Interno Atribuído: {codigo_processo} - {titulo_processo}"
            titulo_header = "NOVO PROCESSO ATRIBUÍDO"
            subtitulo = f"Você foi definido como o responsável pelo novo processo <strong>{codigo_processo}</strong>."
        else:
            assunto = f"Processo Interno Tramitado/Transferido: {codigo_processo} - {titulo_processo}"
            titulo_header = "PROCESSO TRAMITADO / TRANSFERIDO"
            subtitulo = f"O processo <strong>{codigo_processo}</strong> foi tramitado para sua responsabilidade."

        prazos_html = ""
        if prazo_etapa or data_limite:
            prazos_html = "<div style='margin-top: 15px; padding: 12px; background: #f8fafc; border-left: 4px solid #1C3051; border-radius: 4px; font-size: 13px; color: #334155;'>"
            if prazo_etapa:
                prazos_html += f"<p style='margin: 2px 0;'><strong>Prazo da Etapa:</strong> {prazo_etapa}</p>"
            if data_limite:
                prazos_html += f"<p style='margin: 2px 0;'><strong>Data Limite Final:</strong> {data_limite}</p>"
            prazos_html += "</div>"

        btn_html = ""
        if link_acesso:
            btn_html = f"""
            <div style="margin-top: 25px; text-align: center;">
                <a href="{link_acesso}" style="background-color: #1C3051; color: #ffffff; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-weight: bold; font-size: 14px; display: inline-block;">
                    Ver Processo no Sistema
                </a>
            </div>
            """

        corpo_html = f"""
        <div style="font-family: 'Inter', 'Roboto', Arial, sans-serif; max-width: 650px; margin: 0 auto; background: #f8fafc; padding: 20px;">
            <div style="background: #1C3051; color: white; padding: 25px 30px; border-radius: 16px 16px 0 0; text-align: center;">
                <h1 style="margin: 0; font-size: 16px; letter-spacing: 1px;">JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</h1>
                <p style="margin: 6px 0 0; opacity: 0.85; font-size: 12px; font-weight: bold; text-transform: uppercase;">{titulo_header}</p>
            </div>
            <div style="background: white; padding: 30px; border-radius: 0 0 16px 16px; border: 1px solid #e2e8f0; border-top: none;">
                <p style="color: #334155; font-size: 14px; margin-top: 0;">Olá, <strong>{para_nome}</strong>,</p>
                <p style="color: #475569; font-size: 14px; line-height: 1.5;">
                    {subtitulo}
                </p>
                
                <div style="margin: 20px 0; padding: 16px; background: #f1f5f9; border-radius: 8px; border: 1px solid #e2e8f0;">
                    <table style="width: 100%; border-collapse: collapse; font-size: 13px;">
                        <tr>
                            <td style="padding: 4px 0; color: #64748b; font-weight: 500; width: 120px;">Código:</td>
                            <td style="padding: 4px 0; color: #0f172a; font-weight: bold;">{codigo_processo}</td>
                        </tr>
                        <tr>
                            <td style="padding: 4px 0; color: #64748b; font-weight: 500;">Assunto:</td>
                            <td style="padding: 4px 0; color: #0f172a; font-weight: bold;">{titulo_processo}</td>
                        </tr>
                        <tr>
                            <td style="padding: 4px 0; color: #64748b; font-weight: 500;">Área Atual:</td>
                            <td style="padding: 4px 0; color: #0f172a;"><span style="background: #e2e8f0; padding: 2px 8px; border-radius: 4px; font-weight: 600;">{area}</span></td>
                        </tr>
                        <tr>
                            <td style="padding: 4px 0; color: #64748b; font-weight: 500;">Remetente:</td>
                            <td style="padding: 4px 0; color: #0f172a;">{remetente_nome}</td>
                        </tr>
                    </table>
                </div>

                {prazos_html}

                <div style="margin-top: 20px;">
                    <p style="color: #64748b; font-size: 12px; margin-bottom: 4px; font-weight: 600;">Descrição / Observações:</p>
                    <div style="background: #ffffff; border: 1px solid #cbd5e1; padding: 12px; border-radius: 6px; color: #334155; font-size: 13px; line-height: 1.4; white-space: pre-wrap;">{descricao}</div>
                </div>

                {btn_html}

                <div style="margin-top: 30px; text-align: center; border-top: 1px solid #e2e8f0; padding-top: 20px;">
                    <p style="color: #64748b; font-size: 12px; margin: 0; font-weight: bold;">Sistema Gestor de Tarefas - Processos Internos</p>
                    <p style="color: #94a3b8; font-size: 10px; margin: 5px 0 0;">Esta é uma mensagem automática enviada pelo sistema.</p>
                </div>
            </div>
        </div>
        """

        return await self.enviar_email(para=para_email, assunto=assunto, corpo_html=corpo_html)


email_service = EmailService()

