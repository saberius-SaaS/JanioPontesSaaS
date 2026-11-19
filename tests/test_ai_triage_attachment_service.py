"""
Testes Unitários Automatizados - Gestão e Repasse de Anexos na Triagem IA
Rigor P0: Zero chamadas HTTP reais, 100% síncronos (def test_...), < 500ms por teste.
"""
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
import pytest

from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service
from app.services.central_atendimento.ai_triage_service import ai_triage_service
from app.services.central_atendimento.ai_triage_attachment_service import (
    ai_triage_attachment_service,
    AiTriageAttachmentService
)


def test_extrair_metadados_anexos_pdf_e_imagem():
    """Valida extração e normalização de metadados para PDF e imagem no payload do Chatwoot."""
    svc = AiTriageAttachmentService()
    payload = {
        "attachments": [
            {
                "id": 101,
                "file_type": "file",
                "data_url": "/rails/active_storage/blobs/redirect/123/guia_das_outubro.pdf",
                "extension": "pdf",
                "file_size": 204800
            },
            {
                "id": 102,
                "file_type": "image",
                "data_url": "https://chat.janiopontes.com.br/rails/active_storage/blobs/redirect/456/comprovante_pix.png",
                "extension": "png",
                "file_size": 102400
            }
        ]
    }

    anexos = svc.extrair_metadados_anexos(payload)
    assert len(anexos) == 2

    # PDF
    assert anexos[0]["id"] == 101
    assert anexos[0]["filename"] == "guia_das_outubro.pdf"
    assert anexos[0]["content_type"] == "application/pdf"
    assert anexos[0]["is_documento_ou_imagem"] is True
    assert anexos[0]["is_audio"] is False

    # Imagem
    assert anexos[1]["id"] == 102
    assert anexos[1]["filename"] == "comprovante_pix.png"
    assert anexos[1]["content_type"] == "image/png"
    assert anexos[1]["is_documento_ou_imagem"] is True


def test_extrair_metadados_anexos_sem_nome_gera_fallback_seguro():
    """Valida que URLs sem nome legível geram nomes sequenciais determinísticos."""
    svc = AiTriageAttachmentService()
    payload = {
        "attachments": [
            {
                "id": 201,
                "file_type": "file",
                "data_url": "https://chat.janiopontes.com.br/rails/active_storage/blobs/redirect/789/",
                "extension": "pdf",
                "file_size": 50000
            }
        ]
    }
    anexos = svc.extrair_metadados_anexos(payload)
    assert len(anexos) == 1
    assert anexos[0]["filename"] == "documento_1.pdf"
    assert anexos[0]["content_type"] == "application/pdf"


def test_repassar_anexos_para_conversa_injeta_nota_privada():
    """Valida que repassar_anexos_para_conversa envia como Nota Privada no Chatwoot."""
    svc = AiTriageAttachmentService()
    anexos_mock = [
        {
            "filename": "recibo_irpf.pdf",
            "content_type": "application/pdf",
            "bytes_content": b"%PDF-1.4 mock content",
            "data_url": "/blobs/recibo_irpf.pdf"
        }
    ]

    with patch.object(chatwoot_service, "send_message_with_attachments", new_callable=AsyncMock) as m_send:
        m_send.return_value = {"id": 9999}
        res = asyncio.run(svc.repassar_anexos_para_conversa(
            conversation_id=456,
            account_id=5,
            anexos=anexos_mock
        ))

        assert res is True
        assert m_send.call_count == 1
        k = m_send.call_args[1]
        assert k["conversation_id"] == 456
        assert k["account_id"] == 5
        assert k["is_private"] is True
        assert len(k["files"]) == 1
        assert k["files"][0][0] == "recibo_irpf.pdf"
        assert k["files"][0][1] == b"%PDF-1.4 mock content"
        assert k["files"][0][2] == "application/pdf"


def test_triagem_cliente_envia_apenas_documento_sem_texto_acolhe_e_preserva(db):
    """
    Cenário Solicitado pelo Usuário:
    Cliente não digita texto na primeira mensagem, mas envia um documento.
    A IA deve:
    1. Turno 1: Acolher cordialmente acusando recebimento do documento e perguntar o setor.
    2. Preservar o anexo na sessão ativa.
    3. Turno 2: Quando o cliente diz 'Fiscal', rotear para FISCAL e injetar o documento na nova conversa.
    """
    payload_turno1 = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "",  # VAZIO: cliente só enviou o documento
        "account": {"id": 1},
        "conversation": {"id": 7001, "account_id": 1},
        "sender": {"phone_number": "+5534999721001", "name": "Janio Pontes"},
        "attachments": [
            {
                "id": 555,
                "file_type": "file",
                "data_url": "/rails/blobs/contrato_social_alfa.pdf",
                "extension": "pdf",
                "file_size": 150000
            }
        ]
    }

    payload_turno2 = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "Por favor, encaminhar para o Departamento Fiscal",
        "account": {"id": 1},
        "conversation": {"id": 7001, "account_id": 1},
        "sender": {"phone_number": "+5534999721001", "name": "Janio Pontes"}
    }

    fake_pdf_bytes = b"%PDF-1.5 fake pdf bytes for testing"

    with patch.object(settings, "AI_TRIAGE_ENABLED", True), \
         patch.object(settings, "AI_TRIAGE_WHITELIST_ONLY", True), \
         patch.object(ai_triage_attachment_service, "baixar_conteudo_anexo", new_callable=AsyncMock) as m_down, \
         patch.object(chatwoot_service, "send_message_with_attachments", new_callable=AsyncMock) as m_send, \
         patch.object(chatwoot_service, "get_or_create_contact", new_callable=AsyncMock) as m_contact, \
         patch.object(chatwoot_service, "get_or_create_conversation", new_callable=AsyncMock) as m_conv, \
         patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as m_req, \
         patch.object(chatwoot_service, "inject_incoming_whatsapp_message", new_callable=AsyncMock) as m_inject, \
         patch.object(chatwoot_service, "ensure_main_account_bot_lock", new_callable=AsyncMock):

        m_down.return_value = fake_pdf_bytes
        m_contact.return_value = 8881
        m_conv.return_value = 9991
        m_send.return_value = {"id": 1}

        # Limpa sessões em memória
        ai_triage_service._session_states.clear()

        # --- TURNO 1: Envio do documento sem texto ---
        res1 = asyncio.run(ai_triage_service.interceptar_e_processar(payload_turno1, db=db))
        assert res1 is True
        assert m_send.call_count == 1

        resposta_turno1 = m_send.call_args[1]["content"]
        # Verifica se acolheu cordialmente mencionando o documento
        assert "Recebi o seu documento" in resposta_turno1
        assert "departamento" in resposta_turno1.lower()

        # Verifica se o anexo foi guardado na sessão
        digits = "5534999721001"
        assert digits in ai_triage_service._session_states
        sessao = ai_triage_service._session_states[digits]
        assert "anexos" in sessao
        assert len(sessao["anexos"]) == 1
        assert sessao["anexos"][0]["filename"] == "contrato_social_alfa.pdf"
        assert sessao["anexos"][0]["bytes_content"] == fake_pdf_bytes

        # --- TURNO 2: Cliente define o setor ---
        res2 = asyncio.run(ai_triage_service.interceptar_e_processar(payload_turno2, db=db))
        assert res2 is True

        # Verifica que o roteamento ocorreu para o Fiscal (Conta 5)
        # 1. Obteve/criou contato na conta 5
        assert m_contact.call_args[1]["account_id"] == settings.CHATWOOT_ACCOUNT_FISCAL
        # 2. Obteve/criou conversa na conta 5
        assert m_conv.call_args[1]["account_id"] == settings.CHATWOOT_ACCOUNT_FISCAL

        # 3. Verifica se o documento acumulado foi injetado como Nota Privada na nova conversa
        chamadas_send = m_send.call_args_list
        # Deve haver a mensagem de repasse de anexo com files e is_private=True
        anexo_injetado = False
        for c in chamadas_send:
            kwargs = c[1]
            if kwargs.get("is_private") is True and kwargs.get("files"):
                anexo_injetado = True
                assert kwargs["account_id"] == settings.CHATWOOT_ACCOUNT_FISCAL
                assert kwargs["conversation_id"] == 9991
                assert kwargs["files"][0][0] == "contrato_social_alfa.pdf"
                assert kwargs["files"][0][1] == fake_pdf_bytes

        assert anexo_injetado is True, "O anexo acumulado do turno 1 não foi injetado na nova conversa!"
