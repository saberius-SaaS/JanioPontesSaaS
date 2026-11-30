import re
import unicodedata
from fastapi import Request, HTTPException
from sqlalchemy.orm import Session
from typing import Optional, Dict
import logging

from app.core.config import settings
from app.models.usuario import Usuario
from app.models.equipe import Equipe, UsuarioEquipe
from app.api.deps import get_user_from_cookie

logger = logging.getLogger(__name__)

MAPA_NOMES_AREAS = {
    "DIRETORIA": "Diretoria",
    "SOCIETARIO": "Societário",
    "PESSOAL": "Pessoal",
    "FISCAL": "Fiscal",
    "CONTABIL": "Contábil"
}

OPCOES_MENU_TRIAGEM = {
    "1", "2", "3", "4", "5",
    "depto fiscal", "setor fiscal", "fiscal",
    "depto pessoal", "setor pessoal", "pessoal", "dp", "rh",
    "depto societario", "setor societario", "societario",
    "depto contabil", "setor contabil", "contabil", "contabilidade",
    "diretoria", "outros", "outros assuntos", "diretoria / outros", "diretoria / outros assuntos"
}


def _remover_acentos_e_simbolos(texto: Optional[str]) -> str:
    """Normaliza texto para minúsculo sem acentuação."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize('NFKD', str(texto))
    sem_acento = "".join([c for c in nfkd if not unicodedata.combining(c)])
    return " ".join(sem_acento.lower().split())


def _is_opcao_triagem(texto: Optional[str]) -> bool:
    """
    Identifica de forma exaustiva se um texto recebido é uma escolha de menu do bot/Typebot
    (ex: '3', 'Depto Societário', '3. Depto Societário', 'Societário', 'Fiscal', etc.).
    """
    if not texto:
        return False
    clean = _remover_acentos_e_simbolos(texto)
    if clean in OPCOES_MENU_TRIAGEM:
        return True
    import re
    # Remove numeração inicial como '3.', '3 -', '3 ', etc.
    clean_sem_num = re.sub(r'^[0-9]+[\.\-\s:]*', '', clean).strip()
    if clean_sem_num in OPCOES_MENU_TRIAGEM:
        return True
    # Remove pontuações e emojis iniciais
    clean_alnum = re.sub(r'^[^a-z0-9]+', '', clean).strip()
    if clean_alnum in OPCOES_MENU_TRIAGEM:
        return True
    clean_alnum_sem_num = re.sub(r'^[0-9]+[\.\-\s:]*', '', clean_alnum).strip()
    if clean_alnum_sem_num in OPCOES_MENU_TRIAGEM:
        return True
    return False


def _normalizar_texto_comparacao(texto: Optional[str]) -> str:
    """
    Remove prefixos de sincronização de data/hora (ex: '🕒 [Enviada pelo cliente em 16/10 09:30]:\n')
    e espaços/quebras extras e acentos para comparar com precisão se a mensagem do cliente já foi entregue.
    """
    if not texto:
        return ""
    txt = str(texto).strip().lower()
    if "]:\n" in txt and ("🕒" in txt or "enviada pelo cliente" in txt):
        txt = txt.split("]:\n", 1)[-1].strip()
    elif "]:" in txt and ("🕒" in txt or "enviada pelo cliente" in txt):
        txt = txt.split("]:", 1)[-1].strip()
    return _remover_acentos_e_simbolos(txt)


def _normalizar_departamento(nome: str) -> str:
    """Normaliza o nome do departamento removendo acentos e convertendo para maiúsculo."""
    if not nome:
        return ""
    nfkd = unicodedata.normalize('NFKD', str(nome))
    sem_acento = "".join([c for c in nfkd if not unicodedata.combining(c)])
    return sem_acento.upper().strip()


def _obter_usuario_atual(request: Request, db: Session) -> Optional[Usuario]:
    """Tenta obter o usuário atual via cookie ou retorna primeiro usuário ativo se dev/fallback."""
    user = get_user_from_cookie(request, db)
    if user:
        return user
    try:
        from sqlalchemy import text
        db.rollback()
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        admin_user = db.query(Usuario).filter(Usuario.ativo == True, Usuario.nivel.in_(["ADMIN", "MASTER"])).first()
        if admin_user:
            return admin_user
        return db.query(Usuario).filter(Usuario.ativo == True).first()
    except Exception:
        admin_user = db.query(Usuario).filter(Usuario.ativo == True, Usuario.nivel.in_(["ADMIN", "MASTER"])).first()
        if admin_user:
            return admin_user
        return db.query(Usuario).filter(Usuario.ativo == True).first()


def _obter_contas_permitidas_usuario(user: Optional[Usuario], db: Session) -> Dict[str, int]:
    """
    Retorna o dicionário {AREA_KEY: ACCOUNT_ID} ao qual o usuário possui permissão de acesso.
    - Usuários ADMIN/MASTER acessam TODAS as áreas.
    - Usuários comuns acessam APENAS as áreas correspondentes aos Departamentos (Equipes) aos quais estão vinculados.
    """
    if not user:
        return {}

    if (user.nivel or "").upper() in ("ADMIN", "MASTER"):
        return dict(settings.CHATWOOT_AREA_ACCOUNTS)

    equipes_user = db.query(Equipe.departamento).join(
        UsuarioEquipe, UsuarioEquipe.equipe_id == Equipe.id
    ).filter(UsuarioEquipe.usuario_id == user.id).all()

    deps_user = set(_normalizar_departamento(eq[0]) for eq in equipes_user if eq[0])

    contas_permitidas = {}
    for area_key, acc_id in settings.CHATWOOT_AREA_ACCOUNTS.items():
        norm_key = _normalizar_departamento(area_key)
        if norm_key in deps_user:
            contas_permitidas[area_key] = acc_id

    return contas_permitidas


def _validar_permissao_conta(user: Optional[Usuario], account_id: int, db: Session):
    """
    Valida se o usuário logado possui permissão para acessar ou interagir com uma conta/departamento do Chatwoot.
    Levanta HTTPException 403 se o acesso for negado.
    """
    contas_permitidas = _obter_contas_permitidas_usuario(user, db)
    allowed_ids = set(contas_permitidas.values())
    if (user and (user.nivel or "").upper() in ("ADMIN", "MASTER")) or account_id == settings.CHATWOOT_ACCOUNT_ID:
        allowed_ids.add(settings.CHATWOOT_ACCOUNT_ID)

    if account_id not in allowed_ids:
        user_name = user.nome if user else "Desconhecido"
        logger.warning(f"[ACESSO NEGADO] Usuário '{user_name}' tentou acessar a conta {account_id} sem permissão de departamento.")
        raise HTTPException(
            status_code=403,
            detail="Acesso negado: Você não possui permissão para visualizar ou interagir com esta pasta/departamento."
        )


def _parse_timestamp(val) -> int:
    """Converte com segurança diferentes formatos de data/timestamp (Unix seg/ms, ISO-8601, string) para Unix timestamp inteiro em segundos."""
    if not val:
        return 0
    if isinstance(val, (int, float)):
        ts = int(val)
        if ts > 100_000_000_000:
            return ts // 1000
        return ts
    if isinstance(val, str):
        val = val.strip()
        if val.isdigit():
            ts = int(val)
            if ts > 100_000_000_000:
                return ts // 1000
            return ts
        try:
            from datetime import datetime
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            return int(dt.timestamp())
        except Exception:
            return 0
    return 0


def _is_incoming_message(msg: dict) -> bool:
    """Verifica de forma exaustiva se uma mensagem foi enviada pelo cliente (incoming)."""
    if not isinstance(msg, dict):
        return False
    m_type = msg.get("message_type")
    if m_type in (0, "0", "incoming"):
        return True
    s_type = str(msg.get("sender_type") or "").lower()
    if s_type in ("contact", "contact_inbox"):
        return True
    sender = msg.get("sender")
    if isinstance(sender, dict):
        if str(sender.get("type") or "").lower() == "contact":
            return True
    return False


def _is_outgoing_message(msg: dict) -> bool:
    """Verifica de forma exaustiva se uma mensagem foi enviada pela empresa/atendente (outgoing)."""
    if not isinstance(msg, dict):
        return False
    m_type = msg.get("message_type")
    if m_type in (1, "1", "outgoing"):
        return True
    s_type = str(msg.get("sender_type") or "").lower()
    if s_type in ("user", "agent"):
        return True
    sender = msg.get("sender")
    if isinstance(sender, dict):
        if str(sender.get("type") or "").lower() in ("user", "agent"):
            return True
    return False


def _is_template_message(msg: dict) -> bool:
    """Verifica se a mensagem é um template oficial da Meta ou log de template."""
    if not isinstance(msg, dict):
        return False
    if msg.get("message_type") in (3, "3", "template"):
        return True
    c_attrs = msg.get("content_attributes") or {}
    if c_attrs.get("is_template_log") or c_attrs.get("template_name"):
        return True
    content = str(msg.get("content") or "")
    if "[WhatsApp Enviado]" in content:
        return True
    return False


def _calcular_can_reply_conversa(conv_dict: Optional[dict] = None, messages: Optional[list] = None) -> bool:
    """
    Calcula se a janela de 24 horas da Meta para WhatsApp está aberta.
    
    Regras Meta WhatsApp:
    1. A janela de 24 horas é aberta ESTRITAMENTE por mensagem recebida do cliente (incoming).
    2. Se o Chatwoot informou explicitamente can_reply=False no objeto da conversa, respeita False.
    3. Quando o histórico completo de mensagens é fornecido (ex: endpoint /mensagens):
       - Se não houver NENHUMA mensagem incoming do cliente (ex: apenas template enviado ou conversa
         iniciada pela empresa onde o cliente ainda não respondeu), a janela está FECHADA (False).
       - Se a mensagem mais recente do cliente tiver mais de 24 horas (86400s), a janela está EXPIRADA (False).
       - Se houver mensagem recente do cliente (<= 24h), verifica se POSTERIORMENTE a ela houve qualquer
         falha de entrega da Meta (ex: erro 131047 / re-engagement). Se houve falha posterior, a janela está FECHADA (False).
       - Caso contrário, a janela está ABERTA (True).
    4. Quando apenas o objeto de resumo da conversa é fornecido (conv_dict da listagem /conversas):
       - Se conv_dict["can_reply"] for False, retorna False.
       - Se a última atividade foi há mais de 24 horas (86400s), retorna False.
       - Se a última mensagem for um Template Meta (_is_template_message), a janela está aguardando o cliente (False).
       - Se a última mensagem tiver falha de entrega (131047), retorna False.
       - Caso contrário, respeita conv_dict.get("can_reply", True).
    """
    import time
    now_ts = int(time.time())

    # Cenário A: Análise detalhada do histórico completo de mensagens (quando messages é fornecido)
    if messages is not None:
        if not messages:
            return bool(conv_dict.get("can_reply", False)) if conv_dict else False

        has_incoming = False
        last_incoming_ts = 0

        for msg in messages:
            if not isinstance(msg, dict):
                continue
            if _is_incoming_message(msg):
                has_incoming = True
                ts = _parse_timestamp(msg.get("created_at"))
                if ts > last_incoming_ts:
                    last_incoming_ts = ts

        # Se nenhuma mensagem do cliente foi encontrada no histórico:
        if not has_incoming:
            return False

        # Se a última mensagem do cliente foi há mais de 24 horas:
        if last_incoming_ts > 0 and (now_ts - last_incoming_ts) > 86400:
            return False

        # Verifica se posteriormente à resposta do cliente (ordem cronológica real por timestamp) houve erro 131047
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            if _is_outgoing_message(msg):
                m_ts = _parse_timestamp(msg.get("created_at"))
                if m_ts > last_incoming_ts:
                    m_status = str(msg.get("status") or "").lower()
                    c_attrs = msg.get("content_attributes") or {}
                    ext_err = str(c_attrs.get("external_error") or "").lower()

                    if msg.get("private") or c_attrs.get("is_template_log"):
                        continue
                    if m_status == "failed" and ("131047" in ext_err or "re-engagement" in ext_err):
                        return False

        return True

    # Cenário B: Análise do resumo da conversa (conv_dict fornecido sem messages)
    conv_dict = conv_dict or {}

    # 1. Se o Chatwoot informou explicitamente can_reply=False, respeita False
    if conv_dict.get("can_reply") is False:
        return False

    # 2. Se a última atividade foi há mais de 24 horas:
    last_act = conv_dict.get("last_activity_at") or conv_dict.get("timestamp")
    if last_act:
        last_act_ts = _parse_timestamp(last_act)
        if last_act_ts > 0 and (now_ts - last_act_ts) > 86400:
            return False

    # 3. Analisa a última mensagem do resumo
    last_m = conv_dict.get("last_non_activity_message") or {}
    if not last_m and conv_dict.get("messages"):
        raw_msgs = conv_dict.get("messages")
        if isinstance(raw_msgs, list) and raw_msgs:
            last_m = raw_msgs[-1]

    if last_m and isinstance(last_m, dict):
        if _is_template_message(last_m):
            return False

        m_status = str(last_m.get("status") or "").lower()
        c_attrs = last_m.get("content_attributes") or {}
        ext_err = str(c_attrs.get("external_error") or "").lower()
        if m_status == "failed" and ("131047" in ext_err or "re-engagement" in ext_err):
            return False

    return conv_dict.get("can_reply", True)


def format_relayed_message_content(content: Optional[str], attachments: Optional[list]) -> str:
    """
    Formata o conteúdo de uma mensagem a ser retransmitida ou sincronizada entre contas,
    garantindo que contatos compartilhados (vCard / Meta contact) e anexos de arquivos
    sejam integralmente preservados com nomes, telefones e links de mídia.
    """
    import re
    msg_content = (content or "").strip()
    atts = attachments or []
    if not isinstance(atts, list):
        atts = []

    contact_cards = []
    att_urls = []

    for att in atts:
        if not isinstance(att, dict):
            continue
        file_type = (att.get("file_type") or "").lower()

        # 1. Contato compartilhado via WhatsApp
        if file_type == "contact" or "contact" in file_type:
            phone = (att.get("fallback_title") or "").strip()
            meta = att.get("meta") or {}
            first_name = (meta.get("firstName") or meta.get("first_name") or "").strip()
            last_name = (meta.get("lastName") or meta.get("last_name") or "").strip()
            c_name = f"{first_name} {last_name}".strip()
            if not c_name:
                c_name = msg_content if (msg_content and not msg_content.startswith("👤")) else "Contato"

            lines = ["👤 [Contato Compartilhado]"]
            if c_name:
                lines.append(f"Nome: {c_name}")
            if phone:
                lines.append(f"Telefone: {phone}")
            contact_cards.append("\n".join(lines))
            continue

        # 2. Arquivos normais (imagem, documento, áudio, vídeo)
        url = att.get("data_url") or att.get("file_url") or att.get("thumb_url") or att.get("url") or ""
        if url:
            if url.startswith("/"):
                url = f"{settings.CHATWOOT_BASE_URL.rstrip('/')}{url}"
            elif "chatwoot-server-us" in url or "localhost" in url or "127.0.0.1" in url:
                url = re.sub(r"https?://[^/]+", settings.CHATWOOT_BASE_URL.rstrip('/'), url)
            elif url.startswith("http://"):
                url = url.replace("http://", "https://", 1)
            att_urls.append(url)

    if contact_cards:
        return "\n\n".join(contact_cards)

    if att_urls:
        links_str = "\n".join([f"🔗 {u}" for u in att_urls])
        if not msg_content:
            return f"📎 [Arquivo / Foto enviada pelo cliente]:\n{links_str}"
        return f"{msg_content}\n\n📎 [Anexo enviado pelo cliente]:\n{links_str}"

    if not msg_content and atts:
        return "📎 [Arquivo / Foto enviada pelo cliente]"

    return msg_content


def resolver_nome_setor(
    account_id: Optional[int] = None,
    user: Optional[Usuario] = None,
    area: Optional[str] = None
) -> str:
    """
    Resolve o nome amigável do setor (ex: 'Diretoria', 'Fiscal', 'Societário', 'Pessoal', 'Contábil').
    """
    if area:
        area_norm = _normalizar_departamento(area)
        if area_norm in MAPA_NOMES_AREAS:
            return MAPA_NOMES_AREAS[area_norm]

    if account_id:
        for k, acc in settings.CHATWOOT_AREA_ACCOUNTS.items():
            if acc == account_id:
                norm = _normalizar_departamento(k)
                return MAPA_NOMES_AREAS.get(norm, k.capitalize())

    # Fallback se for Conta 1 ou sem conta/área definida
    if user and (user.nivel or "").upper() in ("ADMIN", "MASTER"):
        return "Diretoria"

    return "Diretoria"


def formatar_mensagem_com_atendente(
    content: str,
    user: Optional[Usuario],
    account_id: Optional[int] = None,
    area: Optional[str] = None
) -> str:
    """
    Injeta o cabeçalho do atendente e setor no padrão do WhatsApp:
    *Nome Sobrenome - Setor:*
    Mensagem...
    """
    texto = (content or "").strip()
    if not texto:
        return ""

    # Preserva comandos de atalho de chat (ex: #f, #fiscal, #s, #p, #c, #d)
    if texto.startswith("#"):
        return texto

    # Evita dupla injeção se a mensagem já possuir cabeçalho formatado
    if re.match(r"^\*[^\*\n]+ - (?:Diretoria|Societário|Societario|Pessoal|Fiscal|Contábil|Contabil|Atendimento):\*\s*\n?", texto, re.I):
        return texto

    user_nome = (user.nome if user and user.nome else "Atendente").strip()
    setor = resolver_nome_setor(account_id=account_id, user=user, area=area)

    header = f"*{user_nome} - {setor}:*"
    return f"{header}\n{texto}"


def remover_cabecalho_atendente(content: Optional[str]) -> str:
    """
    Remove o cabeçalho de identificação de atendente e setor injetado para envio ao WhatsApp
    (ex: '*Alriane - Societário:*\nOlá' ou '*Alriane - Societário:* Olá'), garantindo que
    o painel da Central de Atendimento exiba o conteúdo limpo e sem duplicações com o avatar/nome.
    """
    if not content:
        return ""
    return re.sub(
        r"^\s*\*([^\*\n]+) - ([^\*\n]+):\*\s*",
        "",
        str(content)
    ).strip()



