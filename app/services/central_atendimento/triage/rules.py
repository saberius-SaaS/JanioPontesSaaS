"""
Regras de Negócio, Constantes e Formatação da Triagem IA (Nativa)
Central de Atendimento - Janio Pontes Contabilidade
"""
import re
import logging
from datetime import datetime, time
from typing import Optional, List, Dict, Any, Tuple

from app.core.config import settings
from app.core.timezone import agora_br, para_brasilia, formatar_brasilia
from app.core.chatwoot_service import _phones_match
from app.services.central_atendimento.ai_triage_crm_service import CRMContext

logger = logging.getLogger(__name__)

# Palavras-chave para gatilho imediato de fallback/menu
GATILHOS_MENU_FALLBACK = {
    "menu", "opcoes", "opções", "menu de opcoes", "menu de opções",
    "atendente", "falar com atendente", "humano", "atendimento humano",
    "voltar", "ajuda", "0", "#"
}

# Palavras-chave que caracterizam saudação pura e abertura explícita de atendimento
GATILHOS_ABERTURA = {
    "ola", "olá", "oi", "oie", "opa", "bom dia", "boa tarde", "boa noite",
    "ola!", "olá!", "oi!", "oie!", "opa!", "bom dia!", "boa tarde!", "boa noite!",
    "ola bom dia", "olá bom dia", "olá, bom dia", "ola, bom dia", "olá, bom dia!", "ola, bom dia!",
    "oi bom dia", "oi, bom dia", "oi, bom dia!", "opa bom dia", "opa, bom dia", "opa, bom dia!",
    "ola boa tarde", "olá boa tarde", "olá, boa tarde", "ola, boa tarde", "olá, boa tarde!", "ola, boa tarde!",
    "oi boa tarde", "oi, boa tarde", "oi, boa tarde!", "opa boa tarde", "opa, boa tarde", "opa, boa tarde!",
    "ola boa noite", "olá boa noite", "olá, boa noite", "ola, boa noite", "olá, boa noite!", "ola, boa noite!",
    "oi boa noite", "oi, boa noite", "oi, boa noite!", "opa boa noite", "opa, boa noite", "opa, boa noite!",
    "ola tudo bem", "olá tudo bem", "olá, tudo bem", "ola, tudo bem", "olá, tudo bem?", "ola, tudo bem?",
    "oi tudo bem", "oi, tudo bem", "oi, tudo bem?", "opa tudo bem", "opa, tudo bem", "opa, tudo bem?",
    "tudo bem", "tudo bem?", "tudo bom", "tudo bom?", "como vai", "como vai?",
    "iniciar", "inicio", "início", "comecar", "começar"
}

# Matriz Oficial de Mapeamento Departamental
MATRIZ_DEPARTAMENTOS = {
    "PESSOAL": {
        "nome": "Pessoal",
        "conta_id": settings.CHATWOOT_ACCOUNT_PESSOAL,
        "inbox_id": settings.CHATWOOT_INBOX_PESSOAL,
        "telefone_meta": settings.CHATWOOT_AREA_INBOX_PHONES.get("PESSOAL", "+5534331862194"),
        "escopo": "Folha de pagamento, férias, rescisão, admissão, holerite, informe de rendimentos, FGTS, eSocial, ponto, colaboradores."
    },
    "FISCAL": {
        "nome": "Fiscal",
        "conta_id": settings.CHATWOOT_ACCOUNT_FISCAL,
        "inbox_id": settings.CHATWOOT_INBOX_FISCAL,
        "telefone_meta": settings.CHATWOOT_AREA_INBOX_PHONES.get("FISCAL", "+5534331862195"),
        "escopo": "Apuração de impostos, DAS, emissão de NF, livros fiscais, ICMS, ISS, Simples Nacional, SPED Fiscal, retenções, guias tributárias."
    },
    "CONTABIL": {
        "nome": "Contábil",
        "conta_id": settings.CHATWOOT_ACCOUNT_CONTABIL,
        "inbox_id": settings.CHATWOOT_INBOX_CONTABIL,
        "telefone_meta": settings.CHATWOOT_AREA_INBOX_PHONES.get("CONTABIL", "+5534331862196"),
        "escopo": "Balancete, DRE, conciliação bancária, fechamento de balanço, IRPJ, distribuição de lucros, contabilidade geral, extratos para contabilidade."
    },
    "SOCIETARIO": {
        "nome": "Societário",
        "conta_id": settings.CHATWOOT_ACCOUNT_SOCIETARIO,
        "inbox_id": settings.CHATWOOT_INBOX_SOCIETARIO,
        "telefone_meta": settings.CHATWOOT_AREA_INBOX_PHONES.get("SOCIETARIO", "+5534331862193"),
        "escopo": "Abertura de empresa, alteração contratual, encerramento/baixa, alvarás, certidões negativas (CND), Junta Comercial, CNPJ, DBE."
    },
    "DIRETORIA": {
        "nome": "Diretoria",
        "conta_id": settings.CHATWOOT_ACCOUNT_DIRETORIA,
        "inbox_id": settings.CHATWOOT_INBOX_DIRETORIA,
        "telefone_meta": settings.CHATWOOT_AREA_INBOX_PHONES.get("DIRETORIA", "+5534331862192"),
        "escopo": "Parcerias, contratos de honorários, gerência geral, assuntos confidenciais, reclamações/elogios diretos, temas institucionais."
    }
}


def eh_mensagem_abertura(texto: str) -> bool:
    """
    Identifica se a mensagem é uma saudação ou abertura de conversa,
    com tolerância a pontuações, saudações compostas ('Olá, bom dia!') e pequenas variações.
    """
    if not texto:
        return False
    t_clean = re.sub(r'[\r\n\t]+', ' ', str(texto).lower()).strip()
    t_sem_pont = re.sub(r'[^\w\s]', ' ', t_clean)
    t_norm = re.sub(r'\s+', ' ', t_sem_pont).strip()

    if not t_norm:
        return False

    if t_clean in GATILHOS_ABERTURA or t_norm in GATILHOS_ABERTURA:
        return True

    padrao = (
        r'^(?:ol[aá]|oi|oie|opa)?\s*'
        r'(?:bom dia|boa tarde|boa noite)?\s*'
        r'(?:tudo bem|tudo bom|como vai|como est[aá])?\s*$'
    )
    if re.match(padrao, t_norm):
        return True

    return False


def verificar_se_ja_saudou_pelo_historico(payload_msgs: list, agora_ts: float) -> bool:
    """
    Verifica se a IA já enviou uma saudação válida nesta interação ativa.
    Ignora mensagens de reset administrativo (#reset, 'Ambiente de Testes Resetado', etc.).
    Se houver um comando #reset no histórico, considera apenas mensagens POSTERIORES ao reset.
    """
    if not payload_msgs or not isinstance(payload_msgs, list):
        return False

    def get_msg_time(m: dict) -> float:
        if not isinstance(m, dict):
            return 0.0
        c_at = m.get("created_at")
        if isinstance(c_at, (int, float)):
            return float(c_at)
        return 0.0

    msgs_ordenadas = sorted(payload_msgs, key=get_msg_time)

    ultimo_reset_ts = 0.0
    for m in msgs_ordenadas:
        content_m = str(m.get("content") or "").strip().lower()
        if (
            content_m in ("#reset", "#reiniciar", "#limpar")
            or "resetado com sucesso" in content_m
            or "sessão de triagem reiniciada" in content_m
            or "ambiente de testes resetado" in content_m
        ):
            t = get_msg_time(m)
            if t > ultimo_reset_ts:
                ultimo_reset_ts = t

    for m in msgs_ordenadas:
        if not isinstance(m, dict) or m.get("private"):
            continue
        if m.get("message_type") not in (1, "outgoing"):
            continue
        t = get_msg_time(m)
        if ultimo_reset_ts > 0 and t <= ultimo_reset_ts:
            continue
        if (agora_ts - t) > 1200:
            continue
        content_m = str(m.get("content") or "").strip().lower()
        if (
            "resetado com sucesso" in content_m
            or "sessão de triagem reiniciada" in content_m
            or "ambiente de testes resetado" in content_m
        ):
            continue
        return True

    return False


def verificar_expediente(dt: Optional[datetime] = None) -> Tuple[bool, str]:
    """
    Verifica se o momento da mensagem está no horário comercial.
    OBRIGATÓRIO: Calculado estritamente no fuso horário de Brasília (UTC-3).
    Expediente padrão: Segunda a Sexta, das 08:00 às 12:00 e das 13:00 às 17:00.
    Intervalo de almoço: 12:00 às 13:00.
    """
    agora = para_brasilia(dt) if dt else agora_br()
    if agora is None:
        agora = agora_br()

    weekday = agora.weekday()
    if weekday >= 5:
        dia_nome = "Sábado" if weekday == 5 else "Domingo"
        return False, f"Fim de semana ({dia_nome})"

    hora_atual = agora.time()
    try:
        h_m_ini, m_m_ini = [int(x) for x in settings.EXPEDIENTE_MANHA_INICIO.split(":")]
        hora_manha_ini = time(h_m_ini, m_m_ini)
    except Exception:
        hora_manha_ini = time(8, 0)

    try:
        h_m_fim, m_m_fim = [int(x) for x in settings.EXPEDIENTE_MANHA_FIM.split(":")]
        hora_manha_fim = time(h_m_fim, m_m_fim)
    except Exception:
        hora_manha_fim = time(12, 0)

    try:
        h_t_ini, m_t_ini = [int(x) for x in settings.EXPEDIENTE_TARDE_INICIO.split(":")]
        hora_tarde_ini = time(h_t_ini, m_t_ini)
    except Exception:
        hora_tarde_ini = time(13, 0)

    try:
        h_t_fim, m_t_fim = [int(x) for x in settings.EXPEDIENTE_TARDE_FIM.split(":")]
        hora_tarde_fim = time(h_t_fim, m_t_fim)
    except Exception:
        hora_tarde_fim = time(17, 0)

    if hora_atual < hora_manha_ini:
        return False, f"Antes do expediente (início às {hora_manha_ini.strftime('%H:%M')})"

    if hora_manha_fim <= hora_atual < hora_tarde_ini:
        return False, f"Intervalo de almoço ({hora_manha_fim.strftime('%H:%M')} às {hora_tarde_ini.strftime('%H:%M')})"

    if hora_atual >= hora_tarde_fim:
        return False, f"Após o expediente (encerramento às {hora_tarde_fim.strftime('%H:%M')})"

    return True, "Expediente normal"


def obter_saudacao_periodo(dt: Optional[datetime] = None) -> str:
    """
    Retorna o cumprimento contextual de período no fuso horário de Brasília (BRT):
    - 05:00 às 11:59: 'Bom dia'
    - 12:00 às 17:59: 'Boa tarde'
    - 18:00 às 04:59: 'Boa noite'
    """
    agora = para_brasilia(dt) if dt else agora_br()
    if agora is None:
        agora = agora_br()
    h = agora.hour
    if 5 <= h < 12:
        return "Bom dia"
    elif 12 <= h < 18:
        return "Boa tarde"
    else:
        return "Boa noite"


def aplicar_diretriz_saudacao_turno(
    texto_resposta: str,
    ja_saudou: bool,
    saudacao_periodo: str,
    nome_contato: Optional[str] = None
) -> str:
    """
    Garante deterministicamente a regra de ouro conversacional do atendimento:
    - Turno 1 (ja_saudou == False): OBRIGATORIAMENTE contém a saudação de período e nome do cliente.
    - Turnos Subsequentes (ja_saudou == True): PROIBIDO saudações repetidas e vocativos no início.
    """
    t = (texto_resposta or "").strip()
    if not t:
        return t

    primeiro_nome = ""
    if nome_contato:
        cand_nome = nome_contato.strip().split()[0].capitalize()
        if cand_nome.lower() not in ("cliente", "whatsapp", "não", "nao", "desconhecido", "contato"):
            primeiro_nome = cand_nome

    if not ja_saudou:
        tem_saudacao = any(
            re.search(rf'^{re.escape(saud)}[\s,!.-]', t, re.IGNORECASE) or t.lower().startswith(saud.lower())
            for saud in ("bom dia", "boa tarde", "boa noite", "olá", "ola")
        )

        saudacao_completa = f"{saudacao_periodo}, {primeiro_nome}!" if primeiro_nome else f"{saudacao_periodo}!"

        if not tem_saudacao:
            t = f"{saudacao_completa} {t}"
        else:
            if primeiro_nome and primeiro_nome.lower() not in t[:45].lower():
                t = re.sub(
                    r'^(?:bom dia|boa tarde|boa noite|olá|ola)[\s,!.-]*',
                    f"{saudacao_completa} ",
                    t,
                    count=1,
                    flags=re.IGNORECASE
                ).strip()
    else:
        t = re.sub(r'^(?:bom dia|boa tarde|boa noite|olá|ola|oi|oie)[\s,!.-]*', '', t, flags=re.IGNORECASE).strip()
        if primeiro_nome:
            t = re.sub(rf'^{re.escape(primeiro_nome)}[\s,!.-]*', '', t, flags=re.IGNORECASE).strip()
        t = re.sub(r'^cliente[\s,!.-]*', '', t, flags=re.IGNORECASE).strip()
        if t:
            t = t[0].upper() + t[1:]

    return t


def is_admin_phone(telefone: str) -> bool:
    """Verifica se o número pertence à lista de Administradores."""
    if not telefone:
        return False
    for admin_p in settings.ADMIN_PHONES_LIST:
        if _phones_match(admin_p, telefone):
            return True
    return False


def gerar_briefing_privado(
    contexto: CRMContext,
    area_destino: str,
    resumo_demanda: str,
    dt_triagem: Optional[datetime] = None,
    anexo_tipo: Optional[str] = None,
    anexos: Optional[List[dict]] = None,
    depto_recente: Optional[str] = None
) -> str:
    """
    Gera a Nota Privada executiva (Briefing VIP) para a equipe do departamento.
    Garante carimbo de data/hora no padrão oficial de Brasília.
    """
    agora_formatado = formatar_brasilia(dt_triagem or agora_br(), "%d/%m/%Y às %H:%M")

    nome = contexto.nome_contato or "Não identificado"
    cargo = f" ({contexto.cargo_funcao})" if contexto.cargo_funcao else ""
    contato_str = f"{nome}{cargo}"

    empresa = contexto.empresa_principal
    analista_resp = None
    if empresa:
        empresa_nome = empresa.nome_exibicao
        cnpj_str = f" (CNPJ: {empresa.cnpj})" if empresa.cnpj else ""
        empresa_str = f"{empresa_nome}{cnpj_str}"

        if area_destino == "PESSOAL":
            analista_resp = empresa.analista_pessoal
        elif area_destino == "FISCAL":
            analista_resp = empresa.analista_fiscal
        elif area_destino == "CONTABIL":
            analista_resp = empresa.analista_contabil
        elif area_destino == "SOCIETARIO":
            analista_resp = empresa.analista_societario
    else:
        empresa_str = "Não identificada no CRM"

    area_info = MATRIZ_DEPARTAMENTOS.get(area_destino, {})
    area_nome = area_info.get("nome", area_destino.capitalize())

    linha_analista = f"\n• Responsável da Conta: {analista_resp}" if analista_resp else ""
    if anexos:
        nomes = ", ".join([a.get("filename") or "documento" for a in anexos])
        linha_anexo = f"\n• Anexo(s) Recebido(s): {nomes} (Preservado e anexado)"
    elif anexo_tipo:
        linha_anexo = f"\n• Anexo Recebido: {anexo_tipo.capitalize()}"
    else:
        linha_anexo = ""

    linha_recente = ""
    if depto_recente and depto_recente in MATRIZ_DEPARTAMENTOS:
        nome_ant = MATRIZ_DEPARTAMENTOS[depto_recente].get("nome", depto_recente)
        linha_recente = f"\n• Histórico Recente (<24h): Atendimento anterior no setor {nome_ant}"

    briefing = (
        f"📌 RESUMO DA TRIAGEM (IA):\n"
        f"• Contato: {contato_str}\n"
        f"• Empresa: {empresa_str}{linha_analista}\n"
        f"• Setor Solicitado: Departamento {area_nome}{linha_recente}\n"
        f"• Demanda: {resumo_demanda or 'Não detalhada'}\n"
        f"• Horário da Triagem: {agora_formatado}{linha_anexo}"
    )
    return briefing


def gerar_texto_menu_fallback() -> str:
    """Gera o menu numerado padrão de contingência."""
    return (
        "Para direcionarmos seu atendimento com precisão, por favor escolha uma das opções abaixo digitando o número correspondente:\n\n"
        "1️⃣ Depto Pessoal (Folha, férias, admissão, rescisão, eSocial)\n"
        "2️⃣ Depto Fiscal (Notas fiscais, impostos, DAS, livros fiscais)\n"
        "3️⃣ Depto Contábil (Balancetes, conciliação, DRE, IRPJ)\n"
        "4️⃣ Depto Societário (Abertura, alteração de contrato, CND, alvarás)\n"
        "5️⃣ Diretoria / Outros Assuntos"
    )


# Palavras-chave e expressões de agradecimento e despedida cordial
GATILHOS_AGRADECIMENTO_DESPEDIDA = {
    "ok obrigado", "ok obrigada", "ok valeu", "ok, obrigado", "ok, obrigada", "ok, valeu",
    "obrigado", "obrigada", "muito obrigado", "muito obrigada", "valeu", "valeu!", "valeu obrigado",
    "combinado", "combinado!", "combinado obrigado", "combinado, obrigado", "perfeito", "perfeito!",
    "perfeito obrigado", "perfeito, obrigado", "certo obrigado", "certo, obrigado",
    "agradeco", "agradeço", "obrigado pela atencao", "obrigado pela atenção", "obrigado pelo atendimento",
    "bom descanso", "bom fim de semana", "bom final de semana",
    "show", "show!", "show de bola", "show de bola obrigado", "show obrigado",
    "beleza", "beleza!", "blz", "blz!", "beleza obrigado", "beleza, obrigado", "blz obrigado",
    "joia", "joia!", "jóia", "jóia!", "tudo joia", "tudo jóia", "joia obrigado", "jóia obrigado",
    "top", "top!", "top demais", "top obrigado",
    "maravilha", "maravilha!", "maravilha obrigado",
    "tranquilo", "tranquilo!", "tranquilo obrigado", "tudo tranquilo",
    "tudo certo", "tudo certo obrigado", "otimo", "ótimo", "otimo obrigado", "ótimo obrigado"
}


def eh_mensagem_agradecimento_ou_despedida(texto: str) -> bool:
    """
    Identifica se a mensagem do cliente é uma confirmação, agradecimento ou despedida pura
    (ex: 'Ok. Obrigado', 'Valeu!', 'Perfeito, agradeço', 'Combinado', 'Beleza', 'Show', 'Jóia', 'Top', 'Maravilha').
    Garante que perguntas ('?') ou mensagens com novas demandas não sejam classificadas como despedida.
    """
    if not texto:
        return False

    t_raw = str(texto).strip()
    if "?" in t_raw:
        return False

    t_clean = re.sub(r'[\r\n\t]+', ' ', t_raw.lower()).strip()
    t_sem_pont = re.sub(r'[^\w\s]', ' ', t_clean)
    t_norm = re.sub(r'\s+', ' ', t_sem_pont).strip()

    if not t_norm:
        return False

    # Confirmações operacionais simples (sem gratidão/despedida) NÃO encerram nem disparam bot
    if t_norm in ("ok", "ta bom", "tá bom", "ta ok", "tá ok", "certo", "sim", "isso"):
        return False

    palavras = t_norm.split()
    if len(palavras) > 7:
        return False

    # Palavras que indicam nova demanda ou dúvida, impedindo falso positivo
    bloqueadores = {
        "onde", "quando", "como", "qual", "quanto", "preciso", "gostaria",
        "favor", "manda", "envia", "tem", "pode", "cancelar", "mas", "por que", "porque"
    }
    if any(p in bloqueadores for p in palavras):
        return False

    if t_clean in GATILHOS_AGRADECIMENTO_DESPEDIDA or t_norm in GATILHOS_AGRADECIMENTO_DESPEDIDA:
        return True

    padrao = (
        r'^(?:ok|ta bom|tá bom|show|show de bola|beleza|blz|joia|jóia|certo|tudo certo|perfeito|combinado|top|maravilha|tranquilo)?\s*'
        r'(?:muito\s*)?(?:obrigad[oa]|valeu|agrade[cç]o)(?:\s*(?:demais|muito|pela aten[cç][aã]o|bom descanso|bom fim de semana))?$'
    )
    if re.match(padrao, t_norm):
        return True

    return False


def obter_resposta_despedida_cordial(dt: Optional[datetime] = None, nome_contato: Optional[str] = None) -> str:
    """
    Gera uma resposta calorosa e contextual para encerramentos cordiais do cliente,
    evitando que ele fique 'no vácuo' após o atendimento ser encaminhado ou registrado.
    """
    agora = para_brasilia(dt) if dt else agora_br()
    if agora is None:
        agora = agora_br()

    primeiro_nome = ""
    if nome_contato:
        cand_nome = nome_contato.strip().split()[0].capitalize()
        if cand_nome.lower() not in ("cliente", "whatsapp", "não", "nao", "desconhecido", "contato"):
            primeiro_nome = f", {cand_nome}"

    weekday = agora.weekday()
    hora = agora.hour

    if weekday in (5, 6):  # Sábado ou Domingo
        return f"Por nada{primeiro_nome}! Se precisar de mais alguma coisa, estamos à disposição. Tenha um excelente fim de semana! 😊"

    if weekday == 4 and hora >= 17:  # Sexta-feira final do dia
        return f"Por nada{primeiro_nome}! Se precisar de algo mais, estamos à disposição. Um ótimo fim de semana e bom descanso! 😊"

    if hora >= 18 or hora < 8:  # Noite / madrugada
        return f"Por nada{primeiro_nome}! Se precisar de mais alguma coisa, estamos por aqui. Tenha uma ótima noite e um bom descanso! 😊"

    if 12 <= hora < 13:  # Almoço
        return f"Por nada{primeiro_nome}! Nossa equipe dará sequência logo após o almoço. Tenha um ótimo dia! 😊"

    # Horário comercial padrão
    return f"Por nada{primeiro_nome}! Nossa equipe já está com a sua solicitação e dará sequência em breve. Tenha um excelente dia! 😊"

