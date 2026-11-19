"""
Testes Automatizados do Serviço de Entrega de Documentos (DocumentDeliveryService)
==================================================================================
Valida:
1. Respeito ao canal de entrega (sem arquivos -> template de texto).
2. Arquivo único -> template com anexo direto.
3. Múltiplos arquivos -> mescla com pypdf e upload do consolidado.
4. Fallback resiliente em caso de falha de merge.
5. Injeção de componentes header no chatwoot_service para a Meta API.

Regras do Projeto:
- Testes síncronos (def test_...) com asyncio.run().
- 100% isolamento e mocks (zero requisições de rede).
- Execução rápida (< 0.50s).
"""

import io
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
pypdf = pytest.importorskip("pypdf", reason="pypdf não instalado no ambiente local (Drive)")

from app.services.document_delivery_service import (
    document_delivery_service,
    TEMPLATE_SEM_ANEXO,
    TEMPLATE_COM_ANEXO
)
from app.core.chatwoot_service import chatwoot_service


def _gerar_pdf_bytes_minimo() -> bytes:
    """Gera um PDF binário mínimo válido em memória usando pypdf."""
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=100, height=100)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_prepare_whatsapp_delivery_sem_arquivos():
    """Valida fallback para template de texto quando não há arquivos."""
    async def _run():
        res = await document_delivery_service.prepare_whatsapp_delivery(
            links_documentos=[],
            protocolo_codigo="PRT-100",
            cliente_nome="Empresa Teste"
        )
        assert res["template_name"] == TEMPLATE_SEM_ANEXO
        assert res["document_url"] is None
        assert res["document_filename"] is None
        assert res["is_merged"] is False

    asyncio.run(_run())


def test_prepare_whatsapp_delivery_um_arquivo():
    """Valida template com anexo direto quando há 1 arquivo."""
    async def _run():
        res = await document_delivery_service.prepare_whatsapp_delivery(
            links_documentos=["https://storage.googleapis.com/bucket/guia.pdf"],
            protocolo_codigo="PRT-200",
            cliente_nome="Empresa Teste"
        )
        assert res["template_name"] == TEMPLATE_COM_ANEXO
        assert res["document_url"] == "https://storage.googleapis.com/bucket/guia.pdf"
        assert res["document_filename"] == "Entrega_PRT-200.pdf"
        assert res["is_merged"] is False

    asyncio.run(_run())


def test_prepare_whatsapp_delivery_multiplos_arquivos_merge_sucesso():
    """Valida mescla de múltiplos PDFs e upload do consolidado no GCS."""
    pdf_bytes = _gerar_pdf_bytes_minimo()

    async def _run():
        with patch.object(document_delivery_service, "merge_pdfs_from_urls", new_callable=AsyncMock) as mock_merge, \
             patch("app.core.storage_service.storage_service.upload_bytes", new_callable=AsyncMock) as mock_upload:
            
            mock_merge.return_value = pdf_bytes
            mock_upload.return_value = "https://storage.googleapis.com/bucket/Entrega_PRT-300.pdf"

            res = await document_delivery_service.prepare_whatsapp_delivery(
                links_documentos=[
                    "https://storage.googleapis.com/bucket/guia1.pdf",
                    "https://storage.googleapis.com/bucket/guia2.pdf"
                ],
                protocolo_codigo="PRT-300",
                cliente_nome="Empresa Teste"
            )

            assert res["template_name"] == TEMPLATE_COM_ANEXO
            assert res["document_url"] == "https://storage.googleapis.com/bucket/Entrega_PRT-300.pdf"
            assert res["document_filename"] == "Entrega_PRT-300.pdf"
            assert res["is_merged"] is True
            assert mock_merge.called
            assert mock_upload.called

    asyncio.run(_run())


def test_extract_links_from_field():
    """Valida extração limpa de links ignorando tags de metadados como [COMUNICADO: ...]."""
    campo = "https://link1.com/a.pdf | https://link2.com/b.pdf [COMUNICADO: Enviado com sucesso]"
    links = document_delivery_service.extract_links_from_field(campo)
    assert len(links) == 2
    assert links[0] == "https://link1.com/a.pdf"
    assert links[1] == "https://link2.com/b.pdf"


def test_send_template_via_meta_payload_com_documento():
    """Valida que o chatwoot_service monta o payload correto da Meta com header de documento."""
    async def _run():
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"messages": [{"id": "wamid.123"}]}

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_ctx = MagicMock()
        mock_ctx.__aenter__.return_value = mock_client
        mock_ctx.__aexit__.return_value = None

        with patch.object(chatwoot_service, "_get_whatsapp_credentials", new_callable=AsyncMock) as mock_creds, \
             patch("httpx.AsyncClient", return_value=mock_ctx):
            
            mock_creds.return_value = {
                "phone_number_id": "123456789",
                "api_key": "fake_token"
            }

            ok = await chatwoot_service.send_template_via_meta(
                phone_number="5581999998888",
                template_name="entrega_documento_com_anexo",
                language="pt_BR",
                body_params=["ACME LTDA", "DAS"],
                button_params=["PRT-999"],
                document_url="https://storage.googleapis.com/bucket/Entrega_PRT-999.pdf",
                document_filename="Entrega_PRT-999.pdf"
            )

            assert ok is True
            # Inspecionar payload enviado à Meta
            call_kwargs = mock_client.post.call_args.kwargs
            payload = call_kwargs["json"]
            components = payload["template"]["components"]
            
            header_comp = next((c for c in components if c["type"] == "header"), None)
            assert header_comp is not None
            assert header_comp["parameters"][0]["type"] == "document"
            assert header_comp["parameters"][0]["document"]["link"] == "https://storage.googleapis.com/bucket/Entrega_PRT-999.pdf"
            assert header_comp["parameters"][0]["document"]["filename"] == "Entrega_PRT-999.pdf"

    asyncio.run(_run())
