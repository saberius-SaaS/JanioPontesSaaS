import time
from app.services.central_atendimento.helpers import _calcular_can_reply_conversa


def test_can_reply_sem_mensagens_incoming():
    """Garante can_reply False quando nao ha nenhuma mensagem do cliente."""
    messages = [
        {"id": 1, "message_type": 1, "content": "Olá!", "created_at": time.time() - 100},
        {"id": 2, "message_type": 2, "content": "Atribuído a Alriane", "created_at": time.time() - 50}
    ]
    assert _calcular_can_reply_conversa(messages=messages) is False


def test_can_reply_mensagem_cliente_expirada_mais_de_24h():
    """Garante can_reply False quando a ultima mensagem do cliente tem mais de 24 horas."""
    now_ts = int(time.time())
    messages = [
        {"id": 1, "message_type": 0, "content": "Mensagem antiga", "created_at": now_ts - 90000}
    ]
    assert _calcular_can_reply_conversa(messages=messages) is False


def test_can_reply_mensagem_cliente_recente_sem_falhas():
    """Garante can_reply True quando cliente enviou mensagem nas ultimas 24h sem falhas posteriores."""
    now_ts = int(time.time())
    messages = [
        {"id": 1, "message_type": 0, "content": "Tudo bem?", "created_at": now_ts - 3600},
        {"id": 2, "message_type": 1, "content": "Olá! Em que posso ajudar?", "created_at": now_ts - 1800}
    ]
    assert _calcular_can_reply_conversa(messages=messages) is True


def test_can_reply_reabre_janela_apos_erro_131047_anterior_mesmo_fora_de_ordem():
    """
    Garante can_reply True quando o cliente respondeu apos uma falha anterior (erro 131047),
    mesmo que a lista de mensagens retorne fora de ordem cronologica da API.
    """
    now_ts = int(time.time())
    # Mensagens embaralhadas (como retornado pelo Chatwoot)
    messages = [
        # Mensagem do cliente recente (hoje, 10 minutos atras)
        {"id": 36253, "message_type": 0, "content": "ok", "created_at": now_ts - 600},
        # Nota interna recente
        {"id": 36276, "message_type": 1, "private": True, "content": "Nota interna", "created_at": now_ts - 500},
        # Falha antiga de reengajamento (dias atras, antes da resposta)
        {
            "id": 34815,
            "message_type": 1,
            "status": "failed",
            "content_attributes": {"external_error": "131047: re-engagement message"},
            "created_at": now_ts - 150000
        },
        # Mensagem antiga atendente
        {"id": 34063, "message_type": 1, "content": "Encerrando", "created_at": now_ts - 160000}
    ]
    assert _calcular_can_reply_conversa(messages=messages) is True


def test_can_reply_bloqueia_quando_erro_131047_ocorre_posterior_a_resposta_cliente():
    """Garante can_reply False quando uma falha 131047 ocorre estritamente APOS a resposta do cliente."""
    now_ts = int(time.time())
    messages = [
        # Cliente respondeu ha 1 hora
        {"id": 100, "message_type": 0, "content": "Oi", "created_at": now_ts - 3600},
        # Atendente tentou enviar ha 30 minutos e falhou com 131047
        {
            "id": 101,
            "message_type": 1,
            "status": "failed",
            "content_attributes": {"external_error": "131047: re-engagement message"},
            "created_at": now_ts - 1800
        }
    ]
    assert _calcular_can_reply_conversa(messages=messages) is False


def test_can_reply_resumo_conversa():
    """Valida o calculo de can_reply quando apenas o conv_dict de resumo e fornecido."""
    now_ts = int(time.time())
    # 1. Chatwoot informou can_reply False
    assert _calcular_can_reply_conversa(conv_dict={"can_reply": False}) is False

    # 2. Ultima atividade ha mais de 24 horas
    assert _calcular_can_reply_conversa(conv_dict={"can_reply": True, "last_activity_at": now_ts - 90000}) is False

    # 3. Ultima mensagem e template aguardando cliente
    assert _calcular_can_reply_conversa(conv_dict={
        "can_reply": True,
        "last_activity_at": now_ts - 1000,
        "last_non_activity_message": {"message_type": 3, "content": "[WhatsApp Enviado] Template"}
    }) is False

    # 4. Conversa valida ativa
    assert _calcular_can_reply_conversa(conv_dict={
        "can_reply": True,
        "last_activity_at": now_ts - 1000,
        "last_non_activity_message": {"message_type": 0, "content": "Obrigado"}
    }) is True


def test_can_reply_mensagem_cliente_sem_created_at_mock():
    """Garante can_reply True quando mensagem incoming em mock de teste nao possui created_at."""
    messages = [{"id": 1, "message_type": 0, "content": "olá"}]
    assert _calcular_can_reply_conversa(messages=messages) is True

