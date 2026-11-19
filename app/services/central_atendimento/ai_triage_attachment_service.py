"""
Serviço Especializado de Gestão e Repasse de Anexos da Triagem IA
Central de Atendimento - Janio Pontes Contabilidade
"""
import os
import re
import logging
import mimetypes
from urllib.parse import unquote
from typing import Optional, List, Dict, Any, Tuple
import httpx

from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service

logger = logging.getLogger(__name__)


class AiTriageAttachmentService:
    """
    Responsável pela extração, download e injeção de anexos (PDFs, imagens e documentos)
    enviados na Conta 1 para as contas de departamento de destino.
    """

    def extrair_metadados_anexos(self, payload: dict) -> List[Dict[str, Any]]:
        """
        Extrai metadados estruturados dos anexos recebidos no webhook do Chatwoot.
        """
        conversation = payload.get("conversation") or {}
        raw_attachments = payload.get("attachments") or conversation.get("attachments") or []
        if not isinstance(raw_attachments, list):
            return []

        anexos_extraidos = []
        for idx, att in enumerate(raw_attachments):
            if not isinstance(att, dict):
                continue
            ft = (att.get("file_type") or "").lower()
            data_url = att.get("data_url") or att.get("file_url") or ""
            if not data_url:
                continue

            # Determinar se é áudio ou documento/imagem
            is_audio = ft in ("audio", "voice") or data_url.endswith((".oga", ".ogg", ".mp3", ".wav", ".m4a"))
            is_doc_img = ft in ("file", "image") or data_url.endswith(
                (".pdf", ".png", ".jpg", ".jpeg", ".docx", ".doc", ".xlsx", ".xls", ".txt")
            )

            # Extração de nome de arquivo legível
            nome_arquivo = None
            try:
                cand_nome = unquote(data_url.split("/")[-1].split("?")[0])
                if cand_nome and "." in cand_nome:
                    nome_arquivo = cand_nome
            except Exception:
                pass

            ext = (att.get("extension") or "").replace(".", "").lower()
            if not ext and nome_arquivo and "." in nome_arquivo:
                ext = nome_arquivo.rsplit(".", 1)[-1].lower()

            if not nome_arquivo:
                prefix = "audio" if is_audio else ("imagem" if ft == "image" else "documento")
                ext_str = f".{ext}" if ext else (".ogg" if is_audio else ".pdf")
                nome_arquivo = f"{prefix}_{idx + 1}{ext_str}"

            # Mime type
            content_type, _ = mimetypes.guess_type(nome_arquivo)
            if not content_type:
                if is_audio:
                    content_type = "audio/ogg"
                elif ext in ("jpg", "jpeg"):
                    content_type = "image/jpeg"
                elif ext == "png":
                    content_type = "image/png"
                elif ext == "pdf":
                    content_type = "application/pdf"
                else:
                    content_type = "application/octet-stream"

            anexos_extraidos.append({
                "id": att.get("id"),
                "file_type": ft or ("audio" if is_audio else "file"),
                "is_audio": is_audio,
                "is_documento_ou_imagem": is_doc_img or not is_audio,
                "data_url": data_url,
                "filename": nome_arquivo,
                "content_type": content_type,
                "file_size": att.get("file_size") or 0
            })

        return anexos_extraidos

    async def baixar_conteudo_anexo(self, anexo: Dict[str, Any], timeout: float = 6.0) -> Optional[bytes]:
        """
        Baixa os bytes do anexo a partir da URL do Chatwoot (absoluta ou relativa).
        """
        data_url = anexo.get("data_url") or ""
        if not data_url:
            return None

        if data_url.startswith("/"):
            data_url = f"{settings.CHATWOOT_BASE_URL.rstrip('/')}{data_url}"

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.get(data_url)
                if resp.status_code == 200:
                    return resp.content
                logger.warning(f"[AiTriageAttachment] HTTP {resp.status_code} ao baixar anexo: {data_url}")
        except Exception as e:
            logger.warning(f"[AiTriageAttachment] Falha ao baixar anexo '{anexo.get('filename')}': {e}")

        return None

    async def repassar_anexos_para_conversa(
        self,
        conversation_id: int,
        account_id: int,
        anexos: List[Dict[str, Any]]
    ) -> bool:
        """
        Injeta os anexos recebidos como Nota Privada (is_private=True) na conversa de destino,
        garantindo que os operadores do departamento tenham acesso direto ao arquivo no Chatwoot.
        """
        if not anexos or not conversation_id or not account_id:
            return False

        arquivos_para_upload = []
        links_contingencia = []

        for item in anexos:
            fn = item.get("filename") or "documento.pdf"
            ct = item.get("content_type") or "application/octet-stream"
            b_content = item.get("bytes_content")
            d_url = item.get("data_url") or ""

            if b_content:
                arquivos_para_upload.append((fn, b_content, ct))
            elif d_url:
                full_url = f"{settings.CHATWOOT_BASE_URL.rstrip('/')}{d_url}" if d_url.startswith("/") else d_url
                links_contingencia.append(f"• [{fn}]({full_url})")

        sucesso = True
        # 1. Upload dos arquivos baixados via send_message_with_attachments
        if arquivos_para_upload:
            corpo_nota = (
                "📎 **Documento(s) enviado(s) pelo cliente durante a triagem inicial:**\n"
                "Os arquivos foram preservados e estão disponíveis abaixo para visualização e download."
            )
            try:
                res = await chatwoot_service.send_message_with_attachments(
                    conversation_id=conversation_id,
                    content=corpo_nota,
                    is_private=True,
                    account_id=account_id,
                    files=arquivos_para_upload
                )
                if not res:
                    logger.warning(f"[AiTriageAttachment] Falha ao enviar anexos via API na conv #{conversation_id}")
                    sucesso = False
            except Exception as e:
                logger.error(f"[AiTriageAttachment] Erro ao injetar nota privada com anexos: {e}")
                sucesso = False

        # 2. Links de contingência se algum anexo não pôde ser baixado
        if links_contingencia:
            corpo_links = (
                "⚠️ **Links diretos de documentos enviados pelo cliente:**\n"
                + "\n".join(links_contingencia)
            )
            try:
                await chatwoot_service.send_message_with_attachments(
                    conversation_id=conversation_id,
                    content=corpo_links,
                    is_private=True,
                    account_id=account_id
                )
            except Exception as e:
                logger.error(f"[AiTriageAttachment] Erro ao injetar links de contingência: {e}")

        return sucesso


ai_triage_attachment_service = AiTriageAttachmentService()
