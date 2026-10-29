from app.services.central_atendimento.helpers import (
    MAPA_NOMES_AREAS,
    _normalizar_departamento,
    _obter_usuario_atual,
    _obter_contas_permitidas_usuario,
    _validar_permissao_conta,
    _parse_timestamp,
    _calcular_can_reply_conversa,
    _is_incoming_message,
    _is_outgoing_message,
    _is_template_message,
    formatar_mensagem_com_atendente,
    remover_cabecalho_atendente,
    resolver_nome_setor
)


