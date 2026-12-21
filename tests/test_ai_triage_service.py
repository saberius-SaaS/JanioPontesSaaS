"""
Testes Unitários Automatizados - AiTriageService
Rigor: Zero chamadas HTTP reais, 100% síncronos (def test_...), < 500ms por teste.
"""
from datetime import datetime
from unittest.mock import MagicMock, patch
import uuid
import pytest
import asyncio

from app.core.timezone import BRT, agora_br
from app.models.contato import Contato
from app.models.cliente import Cliente
from app.services.central_atendimento.ai_triage_service import (
    AiTriageService,
    buscar_contexto_crm,
    verificar_expediente,
    obter_saudacao_periodo,
    is_admin_phone,
    gerar_briefing_privado,
    eh_mensagem_agradecimento_ou_despedida,
    obter_resposta_despedida_cordial,
    ai_triage_service
)


@pytest.fixture(autouse=True)
def mock_gemini_default():
    """Garante que por padrão nos testes unitários o Gemini externo não realize I/O ou imports pesados."""
    with patch.object(ai_triage_service, "_get_gemini_model", return_value=None):
        yield


def test_identificacao_crm_cliente_unico(db):
    """Valida o enriquecimento cadastral no CRM para contato com empresa única."""
    tenant_id = uuid.uuid4()
    cli = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        cliente="Construtora Alfa Ltda",
        nome_fantasia="Construtora Alfa",
        cnpj="12.345.678/0001-90",
        status="ATIVO"
    )
    db.add(cli)
    db.commit()

    ct = Contato(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        nome="Marcos da Silva",
        telefone="+5534988881234",
        cargo_funcao="Gerente Financeiro",
        cliente_id=cli.id
    )
    db.add(ct)
    db.commit()

    contexto = buscar_contexto_crm(db, "+55 (34) 98888-1234")
    assert contexto.identificado is True
    assert contexto.nome_contato == "Marcos da Silva"
    assert contexto.cargo_funcao == "Gerente Financeiro"
    assert contexto.multiplas_empresas is False
    assert contexto.empresa_principal is not None
    assert contexto.empresa_principal.razao_social == "Construtora Alfa Ltda"
    assert contexto.empresa_principal.cnpj == "12.345.678/0001-90"


def test_desambiguacao_multiplas_empresas(db):
    """Valida identificação de contato vinculado a múltiplas empresas."""
    tenant_id = uuid.uuid4()
    cli1 = Cliente(id=uuid.uuid4(), tenant_id=tenant_id, cliente="Empresa 1 Ltda", status="ATIVO")
    cli2 = Cliente(id=uuid.uuid4(), tenant_id=tenant_id, cliente="Empresa 2 Ltda", status="ATIVO")
    db.add_all([cli1, cli2])
    db.commit()

    ct1 = Contato(id=uuid.uuid4(), tenant_id=tenant_id, nome="Carlos Oliveira", telefone="34991112222", cliente_id=cli1.id)
    ct2 = Contato(id=uuid.uuid4(), tenant_id=tenant_id, nome="Carlos Oliveira", telefone="34991112222", cliente_id=cli2.id)
    db.add_all([ct1, ct2])
    db.commit()

    contexto = buscar_contexto_crm(db, "+5534991112222")
    assert contexto.identificado is True
    assert contexto.multiplas_empresas is True
    assert len(contexto.empresas) == 2

    # Executa triagem esperando resposta de desambiguação
    res = ai_triage_service.processar_triagem(db, "+5534991112222", "Olá, preciso de um serviço")
    assert res.desambiguar_empresas is True
    assert "mais de uma empresa" in res.resposta_cliente
    assert "Empresa 1 Ltda" in res.resposta_cliente
    assert "Empresa 2 Ltda" in res.resposta_cliente


def test_verificar_expediente_fuso_horario_brasilia():
    """Valida cálculo de horário comercial estritamente no fuso BRT (UTC-3) com intervalo de almoço."""
    # Terça-feira (weekday=1) às 10:00 BRT -> Aberto (Manhã 08h-12h)
    dt_manha = datetime(2026, 11, 3, 10, 0, tzinfo=BRT)
    aberto, motivo = verificar_expediente(dt_manha)
    assert aberto is True
    assert "Expediente normal" in motivo

    # Terça-feira às 12:30 BRT -> Fechado (Intervalo de almoço 12h-13h)
    dt_almoco = datetime(2026, 11, 3, 12, 30, tzinfo=BRT)
    aberto, motivo = verificar_expediente(dt_almoco)
    assert aberto is False
    assert "Intervalo de almoço" in motivo

    # Terça-feira às 14:30 BRT -> Aberto (Tarde 13h-17h)
    dt_tarde = datetime(2026, 11, 3, 14, 30, tzinfo=BRT)
    aberto, motivo = verificar_expediente(dt_tarde)
    assert aberto is True
    assert "Expediente normal" in motivo

    # Terça-feira às 17:30 BRT -> Fechado (após as 17h)
    dt_fechado_noite = datetime(2026, 11, 3, 17, 30, tzinfo=BRT)
    aberto, motivo = verificar_expediente(dt_fechado_noite)
    assert aberto is False
    assert "Após o expediente" in motivo

    # Terça-feira às 07:15 BRT -> Fechado (antes das 08h)
    dt_fechado_manha = datetime(2026, 11, 3, 7, 15, tzinfo=BRT)
    aberto, motivo = verificar_expediente(dt_fechado_manha)
    assert aberto is False
    assert "Antes do expediente" in motivo

    # Domingo (weekday=6) às 11:00 BRT -> Fechado (Fim de semana)
    dt_domingo = datetime(2026, 11, 8, 11, 0, tzinfo=BRT)
    aberto, motivo = verificar_expediente(dt_domingo)
    assert aberto is False
    assert "Fim de semana" in motivo


def test_reconhecimento_semantico_todas_as_areas(db):
    """Valida a classificação semântica das 5 áreas da matriz oficial."""
    # Terça-feira em horário comercial
    dt_comercial = datetime(2026, 11, 3, 10, 0, tzinfo=BRT)

    # 1. Depto Pessoal
    r_pessoal = ai_triage_service.processar_triagem(db, "+5534911110001", "Preciso da folha de pagamento e rescisão do funcionário", dt_evento=dt_comercial)
    assert r_pessoal.area_destino == "PESSOAL"
    assert "Departamento Pessoal" in r_pessoal.resposta_cliente

    # 2. Depto Fiscal
    r_fiscal = ai_triage_service.processar_triagem(db, "+5534911110002", "Preciso do cálculo do imposto do Simples Nacional e guia DAS", dt_evento=dt_comercial)
    assert r_fiscal.area_destino == "FISCAL"
    assert "Departamento Fiscal" in r_fiscal.resposta_cliente

    # 3. Depto Contábil
    r_contabil = ai_triage_service.processar_triagem(db, "+5534911110003", "Gostaria de solicitar o balancete e DRE deste trimestre", dt_evento=dt_comercial)
    assert r_contabil.area_destino == "CONTABIL"
    assert "Departamento Contábil" in r_contabil.resposta_cliente

    # 4. Depto Societário
    r_societario = ai_triage_service.processar_triagem(db, "+5534911110004", "Preciso fazer uma alteração contratual na Junta Comercial e emitir CND", dt_evento=dt_comercial)
    assert r_societario.area_destino == "SOCIETARIO"
    assert "Departamento Societário" in r_societario.resposta_cliente

    # 5. Diretoria
    r_diretoria = ai_triage_service.processar_triagem(db, "+5534911110005", "Gostaria de tratar com o Jânio sobre uma proposta de honorários", dt_evento=dt_comercial)
    assert r_diretoria.area_destino == "DIRETORIA"
    assert "Departamento Diretoria" in r_diretoria.resposta_cliente


def test_classificacao_com_gemini_mockado(db):
    """Valida o processamento com Gemini via mock determinístico rápido."""
    mock_model = MagicMock()
    mock_resp = MagicMock()
    mock_resp.text = '{"area": "FISCAL", "resumo": "Solicitação de guia DAS do mês de outubro"}'
    mock_model.generate_content.return_value = mock_resp

    dt_comercial = datetime(2026, 11, 3, 10, 0, tzinfo=BRT)

    with patch.object(ai_triage_service, "_get_gemini_model", return_value=mock_model):
        res = ai_triage_service.processar_triagem(
            db,
            "+5534911110002",
            "Gostaria de saber sobre meus impostos",
            dt_evento=dt_comercial
        )
        assert res.area_destino == "FISCAL"
        assert res.resumo_demanda == "Solicitação de guia DAS do mês de outubro"
        assert "Departamento Fiscal" in res.resposta_cliente


def test_solicitacao_menu_fallback(db):
    """Valida o envio de menu de contingência quando o cliente digita 'menu' ou 'atendente'."""
    res_menu = ai_triage_service.processar_triagem(db, "+5534911110001", "menu")
    assert res_menu.precisa_fallback_menu is True
    assert "1️⃣ Depto Pessoal" in res_menu.resposta_cliente
    assert "2️⃣ Depto Fiscal" in res_menu.resposta_cliente

    res_atendente = ai_triage_service.processar_triagem(db, "+5534911110001", "quero falar com um atendente humano")
    assert res_atendente.precisa_fallback_menu is True


def test_administradores_reconhecimento_e_reset(db):
    """Valida reconhecimento dos números de teste (Janio Pontes e Pedro Lucas) e o comando #reset."""
    # Janio Pontes
    assert is_admin_phone("+5534999721001") is True
    assert is_admin_phone("34999721001") is True

    # Pedro Lucas (incluído na lista de testes)
    assert is_admin_phone("+5534999301703") is True
    assert is_admin_phone("34999301703") is True

    # Número qualquer não admin
    assert is_admin_phone("+5534988880000") is False

    # Comando #reset enviado por administrador (Janio e Pedro)
    res_reset = ai_triage_service.processar_triagem(db, "+5534999721001", "#reset")
    assert res_reset.is_admin is True
    assert res_reset.is_reset is True
    assert "Sessão de triagem reiniciada" in res_reset.resposta_cliente

    res_reset_pedro = ai_triage_service.processar_triagem(db, "+5534999301703", "#reset")
    assert res_reset_pedro.is_admin is True
    assert res_reset_pedro.is_reset is True


def test_geracao_briefing_vip_e_after_hours(db):
    """Valida a geração da nota privada e a resposta com transparência fora do expediente."""
    tenant_id = uuid.uuid4()
    cli = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        cliente="Beta Tech Informática Ltda",
        cnpj="98.765.432/0001-10",
        status="ATIVO"
    )
    db.add(cli)
    db.commit()

    ct = Contato(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        nome="Renata Mendes",
        telefone="+5534999998877",
        cargo_funcao="Diretora de Operações",
        cliente_id=cli.id
    )
    db.add(ct)
    db.commit()

    # Mensagem enviada às 20h00 BRT (Fora do expediente)
    dt_noite = datetime(2026, 11, 4, 20, 0, tzinfo=BRT)
    res = ai_triage_service.processar_triagem(
        db,
        "+5534999998877",
        "Por favor, preciso do cálculo de rescisão urgente",
        dt_evento=dt_noite
    )

    assert res.fora_expediente is True
    assert res.area_destino == "PESSOAL"
    assert "Nosso expediente presencial encerrou às 17h" in res.resposta_cliente
    assert "retornará no próximo dia útil às 08h" in res.resposta_cliente

    # Teste de mensagem recebida no intervalo de almoço (12:30 BRT)
    dt_almoco = datetime(2026, 11, 4, 12, 30, tzinfo=BRT)
    res_almoco = ai_triage_service.processar_triagem(
        db,
        "+5534999998877",
        "Gostaria de falar com o Fiscal sobre nota fiscal",
        dt_evento=dt_almoco
    )
    assert res_almoco.fora_expediente is True
    assert res_almoco.area_destino == "FISCAL"
    assert "intervalo de almoço (12h às 13h)" in res_almoco.resposta_cliente
    assert "retornará às 13h" in res_almoco.resposta_cliente

    # Validação do Briefing VIP da Nota Privada
    assert res.briefing_nota_privada is not None
    assert "RESUMO DA TRIAGEM (IA)" in res.briefing_nota_privada
    assert "Renata Mendes (Diretora de Operações)" in res.briefing_nota_privada
    assert "Beta Tech Informática Ltda (CNPJ: 98.765.432/0001-10)" in res.briefing_nota_privada
    assert "Setor Solicitado: Departamento Pessoal" in res.briefing_nota_privada
    assert "04/11/2026 às 20:00" in res.briefing_nota_privada


def test_rotear_departamento_completo():
    """Passo 4: Valida o roteamento VIP para conta de departamento com Nota Privada e injeção Meta."""
    import asyncio
    from unittest.mock import AsyncMock, patch
    from app.core.config import settings
    from app.core.chatwoot_service import chatwoot_service
    from app.services.central_atendimento.lifecycle import lifecycle_service

    with patch.object(chatwoot_service, "get_or_create_contact", new_callable=AsyncMock) as m_contact, \
         patch.object(chatwoot_service, "get_or_create_conversation", new_callable=AsyncMock) as m_conv, \
         patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as m_req, \
         patch.object(lifecycle_service, "garantir_conversa_aberta", new_callable=AsyncMock) as m_open, \
         patch.object(chatwoot_service, "inject_incoming_whatsapp_message", new_callable=AsyncMock) as m_inject, \
         patch.object(chatwoot_service, "registrar_ativo_departamento") as m_reg, \
         patch.object(chatwoot_service, "toggle_conversation_status", new_callable=AsyncMock) as m_toggle, \
         patch.object(chatwoot_service, "add_conversation_labels", new_callable=AsyncMock) as m_labels:

        m_contact.return_value = 555
        m_conv.return_value = 777
        m_req.return_value = {"id": 123}

        sucesso = asyncio.run(ai_triage_service.rotear_departamento(
            area_destino="FISCAL",
            phone_number="+5534999991234",
            contact_name="Pedro Silva",
            contact_email="pedro@empresa.com",
            briefing_nota_privada="📌 RESUMO VIP DE TESTE",
            resumo_demanda="Dúvida tributária sobre DAS",
            conversation_id_origem=101
        ))

        assert sucesso is True
        # 1. Contato criado na Conta 5 (Fiscal)
        m_contact.assert_awaited_once_with(
            name="Pedro Silva",
            email="pedro@empresa.com",
            phone_number="+5534999991234",
            account_id=settings.CHATWOOT_ACCOUNT_FISCAL,
            inbox_id=settings.CHATWOOT_INBOX_FISCAL
        )
        # 2. Conversa criada na Conta 5
        m_conv.assert_awaited_once_with(
            contact_id=555,
            account_id=settings.CHATWOOT_ACCOUNT_FISCAL,
            inbox_id=settings.CHATWOOT_INBOX_FISCAL
        )
        # 3. Nota Privada com Briefing VIP injetada
        m_req.assert_awaited_once_with(
            method="POST",
            endpoint="conversations/777/messages",
            data={
                "content": "📌 RESUMO VIP DE TESTE",
                "message_type": "outgoing",
                "private": True
            },
            account_id=settings.CHATWOOT_ACCOUNT_FISCAL
        )
        # 4. Status open garantido
        m_open.assert_awaited_once_with(
            conversation_id=777,
            account_id=settings.CHATWOOT_ACCOUNT_FISCAL,
            phone_number="+5534999991234"
        )
        # 5. Meta Webhook Injection para janela 24h
        m_inject.assert_awaited_once()
        # 6. Conversa na Conta 1 encerrada
        m_toggle.assert_awaited_once_with(
            101,
            status="resolved",
            account_id=settings.CHATWOOT_ACCOUNT_ID
        )


def test_interceptar_webhook_com_ia_desabilitada(db):
    """Passo 3: Se AI_TRIAGE_ENABLED=False, deve retornar False sem interferir."""
    import asyncio
    from app.core.config import settings

    payload = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "Olá, preciso de um balancete",
        "account": {"id": 1},
        "conversation": {"id": 100, "account_id": 1},
        "sender": {"phone_number": "+5534999721001", "name": "Janio"}
    }

    with patch.object(settings, "AI_TRIAGE_ENABLED", False):
        res = asyncio.run(ai_triage_service.interceptar_e_processar(payload, db=db))
        assert res is False


def test_interceptar_webhook_whitelist_admin(db):
    """Passo 3: Com whitelist ativa, apenas administradores passam pela IA; clientes normais são ignorados."""
    import asyncio
    from unittest.mock import AsyncMock, patch
    from app.core.config import settings
    from app.core.chatwoot_service import chatwoot_service

    payload_cliente_normal = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "Preciso da minha folha de pagamento",
        "account": {"id": 1},
        "conversation": {"id": 200, "account_id": 1},
        "sender": {"phone_number": "+5534988880000", "name": "Cliente Comum"}
    }

    payload_admin_janio = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "Preciso do balancete contábil da empresa",
        "account": {"id": 1},
        "conversation": {"id": 300, "account_id": 1},
        "sender": {"phone_number": "+5534999721001", "name": "Janio Pontes"}
    }

    with patch.object(settings, "AI_TRIAGE_ENABLED", True), \
         patch.object(settings, "AI_TRIAGE_WHITELIST_ONLY", True), \
         patch.object(chatwoot_service, "send_message_with_attachments", new_callable=AsyncMock) as m_send, \
         patch.object(ai_triage_service, "rotear_departamento", new_callable=AsyncMock) as m_rotear:

        m_rotear.return_value = True

        # 1. Cliente normal -> deve ser ignorado para que o Typebot atenda
        res_normal = asyncio.run(ai_triage_service.interceptar_e_processar(payload_cliente_normal, db=db))
        assert res_normal is False
        m_send.assert_not_called()
        m_rotear.assert_not_called()

        # 2. Administrador -> interceptado com sucesso e roteado
        res_admin = asyncio.run(ai_triage_service.interceptar_e_processar(payload_admin_janio, db=db))
        assert res_admin is True
        m_send.assert_awaited_once()
        m_rotear.assert_awaited_once()
        args, kwargs = m_rotear.call_args
        assert kwargs.get("area_destino") == "CONTABIL"


def test_processamento_audio_multimodal_gemini(db):
    """Valida o suporte a áudio via Gemini multimodal e o acolhimento VIP."""
    mock_model = MagicMock()
    mock_resp = MagicMock()
    mock_resp.text = '{"area": "PESSOAL", "resumo": "Solicitação de folha de pagamento do colaborador"}'
    mock_model.generate_content.return_value = mock_resp

    with patch.object(ai_triage_service, "_get_gemini_model", return_value=mock_model):
        res = ai_triage_service.processar_triagem(
            db=db,
            telefone="+5534999991234",
            mensagem="",
            audio_bytes=b"fake_ogg_bytes_123",
            anexo_tipo="audio"
        )
        assert res.area_destino == "PESSOAL"
        assert res.resumo_demanda == "Solicitação de folha de pagamento do colaborador"
        assert "Entendi perfeitamente sua mensagem de áudio!" in res.resposta_cliente
        assert "• Anexo Recebido: Audio" in res.briefing_nota_privada


def test_processamento_anexo_documento(db):
    """Valida o acolhimento cordial quando o cliente envia documentos/PDFs."""
    res = ai_triage_service.processar_triagem(
        db=db,
        telefone="+5534999991234",
        mensagem="Segue o balancete e conciliação bancária",
        anexo_tipo="documento"
    )
    assert res.area_destino == "CONTABIL"
    assert "Recebi o anexo que você nos enviou!" in res.resposta_cliente
    assert "• Anexo Recebido: Documento" in res.briefing_nota_privada


def test_interceptar_e_processar_dialogo_cordial_ola_sem_area(db, monkeypatch):
    """Valida que saudações como 'Olá' são interceptadas pelo Concierge, respondidas cordialmente e travam o Typebot."""
    import asyncio
    from unittest.mock import patch, AsyncMock
    from app.core.chatwoot_service import chatwoot_service
    from app.core.config import settings

    monkeypatch.setattr(settings, "AI_TRIAGE_ENABLED", True)
    monkeypatch.setattr(settings, "AI_TRIAGE_ADMIN_PHONES", ["+5534999721001"], raising=False)

    payload_ola = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "Olá",
        "conversation": {"id": 836, "account_id": 1},
        "account": {"id": 1},
        "sender": {"phone_number": "+5534999721001", "name": "Janio Pontes"}
    }

    chatwoot_service.limpar_ativo_departamento("+5534999721001")

    with patch.object(chatwoot_service, "send_message_with_attachments", new_callable=AsyncMock) as m_send, \
         patch("app.services.central_atendimento.lifecycle.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock) as m_travar:

        m_send.return_value = {"id": 1234}
        m_travar.return_value = 836

        interceptou = asyncio.run(ai_triage_service.interceptar_e_processar(payload_ola, db=db))

        assert interceptou is True
        m_send.assert_awaited_once()
        sent_msg = m_send.call_args[1]["content"]
        assert any(saudacao in sent_msg for saudacao in ["Bom dia", "Boa tarde", "Boa noite"])
        assert "Seja muito bem-vindo" in sent_msg
        m_travar.assert_awaited_once_with("+5534999721001")


def test_obter_saudacao_periodo_fuso_brasilia():
    """Valida cumprimento contextual de período estritamente no fuso BRT."""
    # Manhã: 05:00 às 11:59
    assert obter_saudacao_periodo(datetime(2026, 11, 3, 5, 0, tzinfo=BRT)) == "Bom dia"
    assert obter_saudacao_periodo(datetime(2026, 11, 3, 9, 30, tzinfo=BRT)) == "Bom dia"
    assert obter_saudacao_periodo(datetime(2026, 11, 3, 11, 59, tzinfo=BRT)) == "Bom dia"

    # Tarde: 12:00 às 17:59
    assert obter_saudacao_periodo(datetime(2026, 11, 3, 12, 0, tzinfo=BRT)) == "Boa tarde"
    assert obter_saudacao_periodo(datetime(2026, 11, 3, 15, 0, tzinfo=BRT)) == "Boa tarde"
    assert obter_saudacao_periodo(datetime(2026, 11, 3, 17, 59, tzinfo=BRT)) == "Boa tarde"

    # Noite: 18:00 às 04:59
    assert obter_saudacao_periodo(datetime(2026, 11, 3, 18, 0, tzinfo=BRT)) == "Boa noite"
    assert obter_saudacao_periodo(datetime(2026, 11, 3, 23, 0, tzinfo=BRT)) == "Boa noite"
    assert obter_saudacao_periodo(datetime(2026, 11, 4, 3, 30, tzinfo=BRT)) == "Boa noite"


def test_roteamento_nominal_profissionais_da_equipe(db):
    """Valida o roteamento inteligente direto ao citar profissionais pelo nome."""
    dt_comercial = datetime(2026, 11, 3, 10, 0, tzinfo=BRT)

    # 1. Pedro -> Diretoria
    r_pedro = ai_triage_service.processar_triagem(db, "+5534911110001", "Quero falar com o Pedro", dt_evento=dt_comercial)
    assert r_pedro.area_destino == "DIRETORIA"
    assert "Diretoria" in r_pedro.resposta_cliente

    # 2. Sílvia -> Pessoal
    r_silvia = ai_triage_service.processar_triagem(db, "+5534911110002", "A Sílvia está?", dt_evento=dt_comercial)
    assert r_silvia.area_destino == "PESSOAL"
    assert "Pessoal" in r_silvia.resposta_cliente

    # 3. Jucélia -> Fiscal
    r_jucelia = ai_triage_service.processar_triagem(db, "+5534911110003", "Preciso falar com a Jucélia", dt_evento=dt_comercial)
    assert r_jucelia.area_destino == "FISCAL"
    assert "Fiscal" in r_jucelia.resposta_cliente

    # 4. Cláudia -> Contábil
    r_claudia = ai_triage_service.processar_triagem(db, "+5534911110004", "Gostaria de tratar com a Cláudia", dt_evento=dt_comercial)
    assert r_claudia.area_destino == "CONTABIL"
    assert "Contábil" in r_claudia.resposta_cliente

    # 5. Alriane -> Societário
    r_alriane = ai_triage_service.processar_triagem(db, "+5534911110005", "Pode me transferir para a Alriane?", dt_evento=dt_comercial)
    assert r_alriane.area_destino == "SOCIETARIO"
    assert "Societário" in r_alriane.resposta_cliente


def test_briefing_privado_com_analista_responsavel_da_conta(db):
    """Valida que o Briefing VIP inclui o analista responsável da conta cadastrado no CRM."""
    tenant_id = uuid.uuid4()
    cli = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        cliente="Tech Solution Serviços Ltda",
        nome_fantasia="Tech Solution",
        cnpj="11.222.333/0001-44",
        status="ATIVO",
        fiscal="Jucélia",
        pessoal="Sílvia",
        contabil="Cláudia",
        societario="Alriane"
    )
    db.add(cli)
    db.commit()

    ct = Contato(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        nome="Lucas Andrade",
        telefone="+5534997776655",
        cliente_id=cli.id
    )
    db.add(ct)
    db.commit()

    dt_comercial = datetime(2026, 11, 3, 10, 0, tzinfo=BRT)

    # Teste para o setor Fiscal
    res_fiscal = ai_triage_service.processar_triagem(
        db,
        "+5534997776655",
        "Dúvida sobre retenção de ISS",
        dt_evento=dt_comercial
    )
    assert res_fiscal.area_destino == "FISCAL"
    assert "• Responsável da Conta: Jucélia" in res_fiscal.briefing_nota_privada
    assert "Tech Solution" in res_fiscal.briefing_nota_privada
    assert "CNPJ: 11.222.333/0001-44" in res_fiscal.briefing_nota_privada

    # Teste para o setor Pessoal
    res_pessoal = ai_triage_service.processar_triagem(
        db,
        "+5534997776655",
        "Aviso prévio e rescisão",
        dt_evento=dt_comercial
    )
    assert res_pessoal.area_destino == "PESSOAL"
    assert "• Responsável da Conta: Sílvia" in res_pessoal.briefing_nota_privada


def test_controle_turno_ja_saudou_sem_repetir_saudacao(db):
    """Valida que quando ja_saudou=True a IA não repete saudações de período nem vocativos cansativos."""
    dt_comercial = datetime(2026, 11, 3, 14, 0, tzinfo=BRT)

    # Turno 1: Primeira mensagem (ja_saudou=False) -> deve conter saudação de período
    r1 = ai_triage_service.processar_triagem(
        db,
        "+5534997776655",
        "Dúvida sobre apuração de impostos",
        dt_evento=dt_comercial,
        ja_saudou=False
    )
    assert r1.area_destino == "FISCAL"
    assert "Boa tarde" in r1.resposta_cliente

    # Turno 2: Mensagem subsequente na mesma conversa (ja_saudou=True) -> NÃO deve conter saudação de período
    r2 = ai_triage_service.processar_triagem(
        db,
        "+5534997776655",
        "Dúvida sobre apuração de impostos",
        dt_evento=dt_comercial,
        ja_saudou=True
    )
    assert r2.area_destino == "FISCAL"
    assert "Boa tarde" not in r2.resposta_cliente
    assert "Já estou transferindo" in r2.resposta_cliente


def test_interceptar_webhook_multiplos_turnos_sessao(db):
    """Valida que o webhook rastreia o estado da sessão e ativa ja_saudou nos turnos seguintes."""
    import asyncio
    from unittest.mock import AsyncMock, patch
    from app.core.config import settings
    from app.core.chatwoot_service import chatwoot_service

    payload_turno1 = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "Olá",
        "account": {"id": 1},
        "conversation": {"id": 999, "account_id": 1},
        "sender": {"phone_number": "+5534999721001", "name": "Janio Pontes"}
    }

    payload_turno2 = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "Consigo falar com alguém do escritório por aqui?",
        "account": {"id": 1},
        "conversation": {"id": 999, "account_id": 1},
        "sender": {"phone_number": "+5534999721001", "name": "Janio Pontes"}
    }

    with patch.object(settings, "AI_TRIAGE_ENABLED", True), \
         patch.object(settings, "AI_TRIAGE_WHITELIST_ONLY", True), \
         patch.object(chatwoot_service, "send_message_with_attachments", new_callable=AsyncMock) as m_send, \
         patch.object(chatwoot_service, "ensure_main_account_bot_lock", new_callable=AsyncMock):

        # Limpar sessão prévia
        ai_triage_service._session_states.clear()

        # Turno 1
        res1 = asyncio.run(ai_triage_service.interceptar_e_processar(payload_turno1, db=db))
        assert res1 is True
        assert m_send.call_count == 1
        conteudo_turno1 = m_send.call_args[1]["content"]
        assert any(s in conteudo_turno1 for s in ("Bom dia", "Boa tarde", "Boa noite", "Olá"))  # Saudação inicial presente conforme horário
        assert "Janio" in conteudo_turno1  # Nome do cliente presente na primeira mensagem

        # Turno 2
        res2 = asyncio.run(ai_triage_service.interceptar_e_processar(payload_turno2, db=db))
        assert res2 is True
        assert m_send.call_count == 2
        conteudo_turno2 = m_send.call_args[1]["content"]
        # No turno 2 de fallback semântico/concierge, não deve repetir a saudação de período nem o nome
        assert not any(s in conteudo_turno2 for s in ("Bom dia", "Boa tarde", "Boa noite"))
        assert not conteudo_turno2.lower().startswith("janio")

        # Turno 3: Se o cliente enviar novamente apenas uma saudação ("Olá"), deve reiniciar como Turno 1
        res3 = asyncio.run(ai_triage_service.interceptar_e_processar(payload_turno1, db=db))
        assert res3 is True
        assert m_send.call_count == 3
        conteudo_turno3 = m_send.call_args[1]["content"]
        assert any(s in conteudo_turno3 for s in ("Bom dia", "Boa tarde", "Boa noite", "Olá"))
        assert "Janio" in conteudo_turno3


def test_aplicar_diretriz_saudacao_turno_unitario():
    """Valida deterministicamente a regra de formatação para Turno 1 e Turnos Subsequentes."""
    from app.services.central_atendimento.ai_triage_service import aplicar_diretriz_saudacao_turno

    # Caso 1: Turno 1 sem saudação gerada pelo modelo -> deve injetar saudação e nome
    t1 = aplicar_diretriz_saudacao_turno(
        texto_resposta="Como posso te ajudar hoje? Pode me dizer do que você precisa eu te direcionar.",
        ja_saudou=False,
        saudacao_periodo="Bom dia",
        nome_contato="Janio Pontes"
    )
    assert t1.startswith("Bom dia, Janio!")
    assert "Como posso te ajudar hoje?" in t1

    # Caso 2: Turno 1 com saudação mas sem nome do cliente -> deve injetar nome do cliente
    t2 = aplicar_diretriz_saudacao_turno(
        texto_resposta="Boa tarde! Seja muito bem-vindo. No que posso te ajudar hoje?",
        ja_saudou=False,
        saudacao_periodo="Boa tarde",
        nome_contato="Marcos da Silva"
    )
    assert t2.startswith("Boa tarde, Marcos!")

    # Caso 3: Turno 2 com saudação repetida e nome repetido gerado pelo modelo -> deve higienizar e remover
    t3 = aplicar_diretriz_saudacao_turno(
        texto_resposta="Boa tarde, Janio! Já estou transferindo seu contato para o Fiscal.",
        ja_saudou=True,
        saudacao_periodo="Boa tarde",
        nome_contato="Janio Pontes"
    )
    assert not any(s in t3.lower() for s in ("boa tarde", "bom dia", "olá"))
    assert not t3.lower().startswith("janio")
    assert t3.startswith("Já estou transferindo seu contato para o Fiscal.")

    # Caso 4: Turno 2 sem saudações -> deve manter intacto e direto
    t4 = aplicar_diretriz_saudacao_turno(
        texto_resposta="Sim, com certeza! Do que você precisa neste momento para eu te direcionar?",
        ja_saudou=True,
        saudacao_periodo="Bom dia",
        nome_contato="Janio Pontes"
    )
    assert t4 == "Sim, com certeza! Do que você precisa neste momento para eu te direcionar?"


def test_reset_seguido_de_ola_bom_dia_garante_saudacao_turno1(db):
    """
    Garante que após a execução do comando #reset (ou mensagens de reset no histórico do Chatwoot),
    uma saudação como 'Olá, bom dia!' seja rigorosamente tratada como Turno 1, contendo
    o nome do cliente e a saudação de horário.
    """
    import asyncio
    from unittest.mock import AsyncMock, patch
    from app.core.config import settings
    from app.core.chatwoot_service import chatwoot_service
    from app.services.central_atendimento.relay_service import MessageRelayService
    relay = MessageRelayService()

    payload_reset = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "#reset",
        "account": {"id": 1},
        "conversation": {"id": 888, "account_id": 1},
        "sender": {"phone_number": "+5534999721001", "name": "Janio Pontes"}
    }

    payload_ola_bom_dia = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "Olá, bom dia!",
        "account": {"id": 1},
        "conversation": {"id": 888, "account_id": 1},
        "sender": {"phone_number": "+5534999721001", "name": "Janio Pontes"}
    }

    with patch.object(settings, "AI_TRIAGE_ENABLED", True), \
         patch.object(settings, "AI_TRIAGE_WHITELIST_ONLY", True), \
         patch.object(chatwoot_service, "send_message_with_attachments", new_callable=AsyncMock) as m_send, \
         patch.object(chatwoot_service, "resolve_other_conversations_for_phone", new_callable=AsyncMock), \
         patch.object(chatwoot_service, "ensure_main_account_bot_lock", new_callable=AsyncMock):

        # 1. Executa o #reset via relay
        r_reset = asyncio.run(relay.processar_mensagem_incoming(payload_reset, db=db))
        assert r_reset is True

        # Verifica se o estado de sessão foi marcado como ja_saudou=False
        digits = "5534999721001"
        assert digits in ai_triage_service._session_states
        assert ai_triage_service._session_states[digits]["ja_saudou"] is False

        # 2. Envia 'Olá, bom dia!'
        r_ola = asyncio.run(ai_triage_service.interceptar_e_processar(payload_ola_bom_dia, db=db))
        assert r_ola is True

        # Deve ter enviado a resposta ao cliente com saudação e nome
        msg_cliente = m_send.call_args[1]["content"]
        assert any(s in msg_cliente for s in ("Bom dia", "Boa tarde", "Boa noite"))
        assert "Jânio" in msg_cliente or "Janio" in msg_cliente

        # A sessão agora deve estar marcada como ja_saudou=True
        assert ai_triage_service._session_states[digits]["ja_saudou"] is True


def test_eh_mensagem_agradecimento_ou_despedida():
    """Valida a detecção de confirmações, agradecimentos e despedidas puras (sem vácuo)."""
    assert eh_mensagem_agradecimento_ou_despedida("Ok. Obrigado") is True
    assert eh_mensagem_agradecimento_ou_despedida("ok obrigado") is True
    assert eh_mensagem_agradecimento_ou_despedida("Valeu!") is True
    assert eh_mensagem_agradecimento_ou_despedida("Muito obrigado, bom descanso") is True
    assert eh_mensagem_agradecimento_ou_despedida("Perfeito, agradeço!") is True
    assert eh_mensagem_agradecimento_ou_despedida("Combinado!") is True
    assert eh_mensagem_agradecimento_ou_despedida("Bom fim de semana") is True
    assert eh_mensagem_agradecimento_ou_despedida("Beleza!") is True
    assert eh_mensagem_agradecimento_ou_despedida("Show") is True
    assert eh_mensagem_agradecimento_ou_despedida("Show de bola obrigado") is True
    assert eh_mensagem_agradecimento_ou_despedida("Jóia!") is True
    assert eh_mensagem_agradecimento_ou_despedida("joia obrigado") is True
    assert eh_mensagem_agradecimento_ou_despedida("Top demais!") is True
    assert eh_mensagem_agradecimento_ou_despedida("Maravilha, obrigado") is True
    assert eh_mensagem_agradecimento_ou_despedida("Tudo certo, valeu!") is True
    assert eh_mensagem_agradecimento_ou_despedida("Tranquilo") is True

    # Mensagens de confirmação simples NÃO devem ser tratadas como despedida pura
    assert eh_mensagem_agradecimento_ou_despedida("Ta bom") is False
    assert eh_mensagem_agradecimento_ou_despedida("tá bom") is False
    assert eh_mensagem_agradecimento_ou_despedida("Ok") is False
    assert eh_mensagem_agradecimento_ou_despedida("ok") is False
    assert eh_mensagem_agradecimento_ou_despedida("Certo") is False

    # Mensagens com dúvidas, perguntas ou novas demandas NÃO devem ser tratadas como despedida pura
    assert eh_mensagem_agradecimento_ou_despedida("Ok, mas quando fica pronto?") is False
    assert eh_mensagem_agradecimento_ou_despedida("Obrigado. Onde posso pagar?") is False
    assert eh_mensagem_agradecimento_ou_despedida("Valeu, preciso também da rescisão") is False
    assert eh_mensagem_agradecimento_ou_despedida("Qual é o valor?") is False


def test_obter_resposta_despedida_cordial_contextual():
    """Valida a geração de respostas cordiais baseadas no dia da semana e horário."""
    # Teste no fim de semana (Sábado - weekday 5)
    dt_sabado = datetime(2026, 11, 21, 11, 0, tzinfo=BRT)
    resp_sabado = obter_resposta_despedida_cordial(dt=dt_sabado, nome_contato="Marcos da Silva")
    assert "Marcos" in resp_sabado
    assert "fim de semana" in resp_sabado

    # Teste em dia de semana horário comercial (Terça-feira 10h)
    dt_comercial = datetime(2026, 11, 24, 10, 0, tzinfo=BRT)
    resp_comercial = obter_resposta_despedida_cordial(dt=dt_comercial, nome_contato="Paula")
    assert "Paula" in resp_comercial
    assert "excelente dia" in resp_comercial

    # Teste em dia de semana à noite (Quarta-feira 20h)
    dt_noite = datetime(2026, 11, 25, 20, 0, tzinfo=BRT)
    resp_noite = obter_resposta_despedida_cordial(dt=dt_noite)
    assert "ótima noite" in resp_noite or "bom descanso" in resp_noite


def test_desambiguacao_selecao_empresa():
    """Valida que quando o cliente seleciona a opção '1' na desambiguação, o sistema confirma a empresa e não fica inerte."""
    from unittest.mock import patch, AsyncMock, MagicMock
    import asyncio
    import time
    from app.services.central_atendimento.ai_triage_service import ai_triage_service
    from app.services.central_atendimento.ai_triage_crm_service import EmpresaContext
    from app.core.chatwoot_service import chatwoot_service
    from app.core.config import settings

    ai_triage_service._session_states.clear()

    emp1 = EmpresaContext(id="101", nome_fantasia="ACONCHEGO MATRIZ", razao_social="ACONCHEGO MATRIZ LTDA")
    emp2 = EmpresaContext(id="102", nome_fantasia="ACONCHEGO FILIAL", razao_social="ACONCHEGO FILIAL LTDA")

    phone = "+5534998766622"
    digits = "5534998766622"
    agora = time.time()
    ai_triage_service._session_states[digits] = {
        "conversation_id": 803,
        "ja_saudou": True,
        "stage": "awaiting_company",
        "empresas": [emp1, emp2],
        "updated_at": agora,
        "anexos": []
    }

    payload = {
        "id": 1234,
        "event": "message_created",
        "message_type": "incoming",
        "content": "1",
        "account": {"id": 1},
        "sender": {"id": 55, "type": "Contact", "name": "Alex", "phone_number": phone},
        "conversation": {
            "id": 803,
            "account_id": 1,
            "status": "open"
        }
    }

    mock_db = MagicMock()

    try:
        with patch.object(settings, "AI_TRIAGE_ENABLED", True), \
             patch.object(settings, "AI_TRIAGE_WHITELIST_ONLY", False), \
             patch.object(chatwoot_service, "send_message_with_attachments", new_callable=AsyncMock) as mock_send, \
             patch.object(chatwoot_service, "ensure_main_account_bot_lock", new_callable=AsyncMock), \
             patch("app.services.central_atendimento.triage.interceptor.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock) as mock_lock:

            mock_send.return_value = {"id": 999}
            mock_lock.return_value = 803

            interceptou = asyncio.run(ai_triage_service.interceptar_e_processar(payload, db=mock_db))

            assert interceptou is True
            mock_send.assert_called_once()
            msg_enviada = mock_send.call_args[1]["content"]
            assert "ACONCHEGO MATRIZ" in msg_enviada
            assert "Como posso te ajudar hoje" in msg_enviada

            # Sessão deve ter registrado a empresa_id_escolhida
            sessao_atual = ai_triage_service._session_states.get(digits)
            assert sessao_atual is not None
            assert sessao_atual.get("empresa_id_escolhida") == "101"
            assert sessao_atual.get("stage") is None
    finally:
        ai_triage_service._session_states.clear()


def test_desambiguacao_escolha_empresa_por_nome(db):
    """Valida que o cliente pode escolher a empresa digitando o nome parcial ou fantasia (ex: 'Matriz')."""
    import time
    from unittest.mock import patch, AsyncMock
    from app.services.central_atendimento.ai_triage_crm_service import EmpresaContext
    from app.core.chatwoot_service import chatwoot_service
    from app.core.config import settings

    emp1 = EmpresaContext(id="101", nome_fantasia="Aconchego Matriz", razao_social="ACONCHEGO MATRIZ LTDA")
    emp2 = EmpresaContext(id="102", nome_fantasia="Aconchego Filial", razao_social="ACONCHEGO FILIAL LTDA")

    phone = "+5534998766633"
    digits = "5534998766633"
    agora = time.time()
    ai_triage_service._session_states[digits] = {
        "conversation_id": 804,
        "ja_saudou": True,
        "stage": "awaiting_company",
        "empresas": [emp1, emp2],
        "updated_at": agora,
        "anexos": []
    }

    payload = {
        "id": 1235,
        "event": "message_created",
        "message_type": "incoming",
        "content": "Aconchego Matriz",
        "account": {"id": 1},
        "sender": {"id": 56, "type": "Contact", "name": "Alex", "phone_number": phone},
        "conversation": {
            "id": 804,
            "account_id": 1,
            "status": "open"
        }
    }

    mock_db = MagicMock()

    try:
        with patch.object(settings, "AI_TRIAGE_ENABLED", True), \
             patch.object(settings, "AI_TRIAGE_WHITELIST_ONLY", False), \
             patch.object(chatwoot_service, "send_message_with_attachments", new_callable=AsyncMock) as mock_send, \
             patch.object(chatwoot_service, "ensure_main_account_bot_lock", new_callable=AsyncMock), \
             patch("app.services.central_atendimento.triage.interceptor.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock) as mock_lock:

            mock_send.return_value = {"id": 1000}
            mock_lock.return_value = 804

            interceptou = asyncio.run(ai_triage_service.interceptar_e_processar(payload, db=mock_db))

            assert interceptou is True
            mock_send.assert_called_once()
            msg_enviada = mock_send.call_args[1]["content"]
            assert "Aconchego Matriz" in msg_enviada

            sessao_atual = ai_triage_service._session_states.get(digits)
            assert sessao_atual is not None
            assert sessao_atual.get("empresa_id_escolhida") == "101"
    finally:
        ai_triage_service._session_states.clear()


def test_desambiguacao_recuperacao_resiliente_historico(db):
    """Valida recuperação do estado de desambiguação pelo histórico do Chatwoot quando sessão em memória foi reiniciada."""
    from unittest.mock import patch, AsyncMock
    from app.services.central_atendimento.ai_triage_crm_service import EmpresaContext, CRMContext
    from app.core.chatwoot_service import chatwoot_service
    from app.core.config import settings

    emp1 = EmpresaContext(id="201", nome_fantasia="JP Contabilidade", razao_social="JANIO PONTES CONTABILIDADE LTDA")
    emp2 = EmpresaContext(id="202", nome_fantasia="MaqSilva", razao_social="MAQSILVA SERV E MANUTENCAO LTDA")

    phone = "+5534999301703"
    digits = "5534999301703"

    # Sessão em memória completamente VAZIA (simulando nova instância Cloud Run)
    ai_triage_service._session_states.clear()

    payload = {
        "id": 9999,
        "event": "message_created",
        "message_type": "incoming",
        "content": "1",
        "account": {"id": 1},
        "sender": {"id": 99, "type": "Contact", "name": "Pedro Lucas", "phone_number": phone},
        "conversation": {
            "id": 1026,
            "account_id": 1,
            "status": "open"
        }
    }

    mock_msgs = [
        {
            "id": 1,
            "message_type": 1,
            "private": False,
            "content": "Identifiquei que você responde por mais de uma empresa em nossa base:\n• 1. JP Contabilidade\n• 2. MaqSilva\nSobre qual dessas empresas gostaria de falar hoje?"
        }
    ]

    mock_db = MagicMock()
    fake_crm = CRMContext(identificado=True, nome_contato="Pedro Lucas", empresas=[emp1, emp2])

    try:
        with patch.object(settings, "AI_TRIAGE_ENABLED", True), \
             patch.object(settings, "AI_TRIAGE_WHITELIST_ONLY", False), \
             patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as mock_req, \
             patch("app.services.central_atendimento.triage.interceptor.buscar_contexto_crm", return_value=fake_crm), \
             patch.object(chatwoot_service, "send_message_with_attachments", new_callable=AsyncMock) as mock_send, \
             patch.object(chatwoot_service, "ensure_main_account_bot_lock", new_callable=AsyncMock), \
             patch("app.services.central_atendimento.triage.interceptor.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock):

            mock_req.return_value = {"payload": mock_msgs}
            mock_send.return_value = {"id": 1001}

            interceptou = asyncio.run(ai_triage_service.interceptar_e_processar(payload, db=mock_db))

            assert interceptou is True
            mock_send.assert_called_once()
            msg_enviada = mock_send.call_args[1]["content"]
            assert "JP Contabilidade" in msg_enviada
            assert "Como posso te ajudar hoje" in msg_enviada

            sessao_atual = ai_triage_service._session_states.get(digits)
            assert sessao_atual is not None
            assert sessao_atual.get("empresa_id_escolhida") == "201"
    finally:
        ai_triage_service._session_states.clear()


def test_relay_nao_bloqueia_opcao_numerica_apos_documento_sem_sessao_em_memoria(db):
    """
    Garante que o MessageRelayService não engole a resposta numérica '1' como opção legada do Typebot
    quando AI_TRIAGE_ENABLED=True e a sessão em memória foi perdida (ex: outra instância Cloud Run),
    recuperando também o anexo enviado antes da desambiguação.
    """
    from unittest.mock import patch, AsyncMock
    from app.services.central_atendimento.relay_service import relay_service
    from app.services.central_atendimento.ai_triage_crm_service import EmpresaContext, CRMContext
    from app.services.central_atendimento.ai_triage_attachment_service import ai_triage_attachment_service
    from app.core.chatwoot_service import chatwoot_service
    from app.core.config import settings

    emp1 = EmpresaContext(id="201", nome_fantasia="JP Contabilidade", razao_social="JANIO PONTES CONTABILIDADE LTDA")
    emp2 = EmpresaContext(id="202", nome_fantasia="MaqSilva", razao_social="MAQSILVA SERV E MANUTENCAO LTDA")

    phone = "+5534999301703"
    digits = "5534999301703"
    ai_triage_service._session_states.clear()
    relay_service._processed_relayed_messages.clear()

    payload = {
        "id": 9998,
        "event": "message_created",
        "message_type": "incoming",
        "content": "1",
        "account": {"id": 1},
        "sender": {"id": 99, "type": "Contact", "name": "Pedro Lucas", "phone_number": phone},
        "conversation": {
            "id": 1026,
            "account_id": 1,
            "status": "open"
        }
    }

    mock_msgs = [
        {
            "id": 10,
            "message_type": 0,
            "private": False,
            "content": "",
            "attachments": [
                {"file_type": "file", "data_url": "https://chatwoot.local/comprovante.pdf"}
            ]
        },
        {
            "id": 11,
            "message_type": 1,
            "private": False,
            "content": "Identifiquei que você responde por mais de uma empresa em nossa base:\n• 1. JP Contabilidade\n• 2. MaqSilva\nSobre qual dessas empresas gostaria de falar hoje?"
        }
    ]

    mock_db = MagicMock()
    fake_crm = CRMContext(identificado=True, nome_contato="Pedro Lucas", empresas=[emp1, emp2])

    try:
        with patch.object(settings, "AI_TRIAGE_ENABLED", True), \
             patch.object(settings, "AI_TRIAGE_WHITELIST_ONLY", False), \
             patch.object(chatwoot_service, "obter_ativo_departamento", return_value=None), \
             patch.object(chatwoot_service, "find_conversation_by_phone", new_callable=AsyncMock, return_value=None), \
             patch.object(chatwoot_service, "find_latest_conversation_by_phone", new_callable=AsyncMock, return_value=None), \
             patch.object(chatwoot_service, "_request", new_callable=AsyncMock) as mock_req, \
             patch("app.services.central_atendimento.triage.interceptor.buscar_contexto_crm", return_value=fake_crm), \
             patch.object(ai_triage_attachment_service, "baixar_conteudo_anexo", new_callable=AsyncMock, return_value=b"%PDF-1.4 fake"), \
             patch.object(chatwoot_service, "send_message_with_attachments", new_callable=AsyncMock) as mock_send, \
             patch("app.services.central_atendimento.triage.interceptor.lifecycle_service.travar_bot_conta_principal", new_callable=AsyncMock):

            mock_req.return_value = {"payload": mock_msgs}
            mock_send.return_value = {"id": 1002}

            resultado = asyncio.run(relay_service.processar_mensagem_incoming(payload, db=mock_db))

            assert resultado is True
            mock_send.assert_called_once()
            msg_enviada = mock_send.call_args[1]["content"]
            assert "JP Contabilidade" in msg_enviada
            assert "Recebi o seu documento!" in msg_enviada

            sessao_atual = ai_triage_service._session_states.get(digits)
            assert sessao_atual is not None
            assert sessao_atual.get("empresa_id_escolhida") == "201"
            assert len(sessao_atual.get("anexos") or []) == 1
            assert sessao_atual["anexos"][0]["filename"] == "comprovante.pdf"
    finally:
        ai_triage_service._session_states.clear()
        relay_service._processed_relayed_messages.clear()








