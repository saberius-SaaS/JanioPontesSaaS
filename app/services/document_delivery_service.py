"""
Serviço de Preparação de Entrega de Documentos (WhatsApp / Portal)
=================================================================
Centraliza a regra de envio de arquivos para WhatsApp:
1. Se não houver arquivo: usa template de texto oficial ('entrega_documento').
2. Se houver 1 arquivo: envia com anexo direto ('entrega_documento_com_anexo').
3. Se houver múltiplos arquivos: mescla os PDFs em um único arquivo consolidado
   via pypdf, faz upload no GCS e envia via template com anexo.
"""

import io
import re
import logging
from typing import List, Optional, Tuple, Dict, Any
import httpx
try:
    import pypdf
except ImportError:
    pypdf = None

from app.core.storage_service import storage_service

logger = logging.getLogger(__name__)

TEMPLATE_SEM_ANEXO = "entrega_documento"
TEMPLATE_COM_ANEXO = "entrega_documento_com_anexo"


class DocumentDeliveryService:
    """Gerencia a consolidação e despacho de arquivos de obrigações contábeis."""

    async def merge_pdfs_from_urls(self, urls: List[str]) -> Optional[bytes]:
        """
        Baixa múltiplos arquivos PDF via HTTP(S) e consolida em um único buffer PDF.
        Retorna bytes do PDF mesclado ou None se falhar.
        """
        if not urls:
            return None

        if not pypdf:
            logger.warning("[PDF MERGE] pypdf não instalado no ambiente. Merge ignorado.")
            return None

        writer = pypdf.PdfWriter()
        total_paginas = 0

        async with httpx.AsyncClient(timeout=15.0) as client:
            for i, url in enumerate(urls):
                try:
                    resp = await client.get(url)
                    if resp.status_code != 200:
                        logger.warning(f"[PDF MERGE] Falha no download do arquivo {i+1} (Status {resp.status_code}): {url}")
                        continue

                    pdf_bytes = resp.content
                    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
                        logger.warning(f"[PDF MERGE] Arquivo {i+1} não parece ser um PDF válido: {url}")
                        continue

                    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
                    for page in reader.pages:
                        writer.add_page(page)
                        total_paginas += 1

                except Exception as e:
                    logger.warning(f"[PDF MERGE ERRO] Erro ao processar arquivo {i+1} ({url}): {e}")

        if total_paginas == 0:
            logger.error("[PDF MERGE] Nenhuma página válida foi extraída dos arquivos fornecidos.")
            return None

        out_buffer = io.BytesIO()
        writer.write(out_buffer)
        return out_buffer.getvalue()

    def extract_links_from_field(self, link_arquivo: Optional[str]) -> List[str]:
        """Extrai URLs limpas do campo link_arquivo, ignorando tags entre colchetes."""
        if not link_arquivo:
            return []
        base_link = re.sub(r'\[.*?\]', '', link_arquivo).strip()
        return [l.strip() for l in base_link.split(' | ') if l.strip().startswith('http')]

    def sanitize_filename(self, name: str) -> str:
        """Gera nome seguro para arquivos."""
        clean = re.sub(r'[^a-zA-Z0-9_.-]', '_', name)
        return clean.strip('_') or "documento"

    async def prepare_whatsapp_delivery(
        self,
        links_documentos: Optional[List[str]],
        protocolo_codigo: str,
        cliente_nome: str = "Cliente"
    ) -> Dict[str, Any]:
        """
        Prepara os parâmetros para envio via WhatsApp Meta API.
        Retorna dicionário com:
        - template_name: 'entrega_documento_com_anexo' ou 'entrega_documento'
        - document_url: URL assinada pública para a Meta baixar o PDF (ou None)
        - document_filename: Nome amigável do PDF para o cliente (ou None)
        """
        safe_prot = self.sanitize_filename(protocolo_codigo or "ENTREGA")
        safe_cliente = self.sanitize_filename(cliente_nome or "Geral")

        # Filtrar links vazios ou inválidos
        valid_links = [l.strip() for l in (links_documentos or []) if l and l.strip().startswith("http")]

        # Caso 1: Sem documentos anexados
        if not valid_links:
            logger.info(f"[DELIVERY WPP] Sem arquivos anexados para {protocolo_codigo}. Usando template de texto.")
            return {
                "template_name": TEMPLATE_SEM_ANEXO,
                "document_url": None,
                "document_filename": None,
                "is_merged": False
            }

        # Caso 2: Apenas 1 documento anexado
        if len(valid_links) == 1:
            doc_url = valid_links[0]
            filename = f"Entrega_{safe_prot}.pdf"
            logger.info(f"[DELIVERY WPP] 1 arquivo identificado para {protocolo_codigo}. Enviando anexo direto.")
            return {
                "template_name": TEMPLATE_COM_ANEXO,
                "document_url": doc_url,
                "document_filename": filename,
                "is_merged": False
            }

        # Caso 3: Múltiplos documentos anexados -> Mesclar em PDF único
        logger.info(f"[DELIVERY WPP] {len(valid_links)} arquivos identificados para {protocolo_codigo}. Iniciando merge...")
        merged_bytes = await self.merge_pdfs_from_urls(valid_links)

        if merged_bytes:
            filename = f"Entrega_{safe_prot}.pdf"
            merged_url = await storage_service.upload_bytes(
                content=merged_bytes,
                filename=filename,
                content_type="application/pdf",
                cliente_nome=safe_cliente
            )

            if merged_url and not merged_url.startswith("ERRO:"):
                logger.info(f"[DELIVERY WPP] PDFs unificados com sucesso para {protocolo_codigo}: {merged_url[:80]}...")
                return {
                    "template_name": TEMPLATE_COM_ANEXO,
                    "document_url": merged_url,
                    "document_filename": filename,
                    "is_merged": True
                }
            else:
                logger.warning(f"[DELIVERY WPP] Falha no upload do PDF unificado para {protocolo_codigo}: {merged_url}")

        # Fallback de segurança: se o merge falhar, usa o primeiro arquivo válido
        logger.warning(f"[DELIVERY WPP] Fallback para o primeiro arquivo de {protocolo_codigo}.")
        return {
            "template_name": TEMPLATE_COM_ANEXO,
            "document_url": valid_links[0],
            "document_filename": f"Entrega_{safe_prot}.pdf",
            "is_merged": False
        }


document_delivery_service = DocumentDeliveryService()
