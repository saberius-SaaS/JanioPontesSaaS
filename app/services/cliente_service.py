"""Client business logic: validations, portal key generation, and panorama timeline."""
import datetime
import json
import logging
import re
import secrets
import string
from uuid import UUID

from sqlalchemy.orm import Session

from app import models
from app.core.timezone import agora_br

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Sanitization & Validation Helpers
# ---------------------------------------------------------------------------

def sanitizar_cnpj(cnpj: str | None) -> str | None:
    """Remove formatting from CNPJ, keeping only digits."""
    if not cnpj:
        return cnpj
    return re.sub(r'\D', '', cnpj.strip()) or None


def sanitizar_responsavel(texto: str | None) -> str | None:
    if not texto:
        return None
    t = texto.strip().strip('-').strip()
    return t if t else None


def validar_e_sanitizar_emails(emails_str: str | None) -> str | None:
    if not emails_str:
        return None
    partes = re.split(r'[;,\n\r]+', emails_str)
    limpos = []
    for parte in partes:
        p = parte.strip().strip('-').strip()
        if not p:
            continue
        if not re.match(r'^[\w\.-]+@[\w\.-]+\.\w+$', p):
            raise ValueError(f"E-mail inválido detectado: {p}")
        limpos.append(p.lower())
    return ", ".join(limpos) if limpos else None


def filtro_formatar_cnpj(value: str | None) -> str:
    """Jinja filter: formats raw CNPJ digits as 00.000.000/0000-00."""
    if not value:
        return '-'
    digits = re.sub(r'\D', '', value)
    if len(digits) == 14:
        return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"
    return value


def gerar_chave_aleatoria() -> str:
    alphabet = string.ascii_uppercase + string.digits
    confusing = ['O', '0', 'I', '1']
    clean_alphabet = [c for c in alphabet if c not in confusing]
    key_chars = [secrets.choice(clean_alphabet) for _ in range(6)]
    return f"JP-{''.join(key_chars)}"


# ---------------------------------------------------------------------------
# Portal Key Generation & Email Dispatch
# ---------------------------------------------------------------------------

def _coletar_emails_cliente(cliente: models.Cliente) -> set[str]:
    """Collect all configured emails from a client record."""
    emails_dest: set[str] = set()
    campos_email = [
        "email", "email_fiscal", "email_contabil",
        "email_pessoal", "email_societario", "email_acesso_sensivel",
    ]
    for campo in campos_email:
        val = getattr(cliente, campo, None)
        if val:
            for part in re.split(r'[;,]', val):
                p_clean = part.strip().lower()
                if p_clean and "@" in p_clean:
                    emails_dest.add(p_clean)

    if cliente.regras_roteamento:
        try:
            regras = json.loads(cliente.regras_roteamento)
            if isinstance(regras, dict):
                for val in regras.values():
                    if isinstance(val, str) and val.strip():
                        for part in re.split(r'[;,]', val):
                            p_clean = part.strip().lower()
                            if p_clean and "@" in p_clean:
                                emails_dest.add(p_clean)
        except Exception as e:
            logger.error(
                "Erro ao parsear regras_roteamento no cliente %s: %s",
                cliente.id, e,
            )

    return emails_dest


async def gerar_e_enviar_chaves_portal(
    db: Session,
    cliente: models.Cliente,
    forcar_todos: bool,
) -> dict:
    """Generate portal access keys and send them via email."""
    emails_dest = _coletar_emails_cliente(cliente)

    if not emails_dest:
        return {"ok": False, "error": "Nenhum e-mail configurado para este cliente."}

    from app.core.security import get_password_hash
    from app.core.email_service import email_service

    try:
        chaves_map = json.loads(cliente.chaves_acesso) if cliente.chaves_acesso else {}
    except Exception:
        chaves_map = {}

    enviados_com_sucesso = []
    assunto = f"Chave de Acesso ao Portal do Cliente - {cliente.cliente}"

    for email in sorted(list(emails_dest)):
        if not forcar_todos and email in chaves_map and chaves_map[email].get("hash"):
            continue

        chave_pura = gerar_chave_aleatoria()
        hash_chave = get_password_hash(chave_pura)

        chaves_map[email] = {
            "hash": hash_chave,
            "gerada_em": agora_br().isoformat(),
        }

        corpo_html = f"""
        <div style="font-family: 'Inter', sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #e2e8f0; border-radius: 8px; background-color: #ffffff;">
            <div style="text-align: center; margin-bottom: 24px; border-bottom: 1px solid #f1f5f9; padding-bottom: 16px;">
                <h2 style="color: #1C3051; margin: 0; font-size: 22px;">Janio Pontes Contabilidade, Soluções e Negócios Ltda</h2>
                <p style="color: #64748b; margin: 4px 0 0 0; font-size: 14px;">Portal do Cliente</p>
            </div>
            <div style="color: #334155; font-size: 15px; line-height: 1.6;">
                <p>Prezado(a) Cliente <strong>{cliente.cliente}</strong>,</p>
                <p>Essa e a chave de Acesso ao <strong>Portal do Cliente</strong> vinculada ao seu e-mail ({email}).</p>

                <div style="text-align: center; margin: 32px 0; background: #f8fafc; border: 1px dashed #cbd5e1; border-radius: 6px; padding: 20px;">
                    <span style="font-family: monospace; font-size: 28px; font-weight: bold; letter-spacing: 2px; color: #1C3051; display: block; margin-bottom: 8px;">{chave_pura}</span>
                    <span style="font-size: 13px; color: #64748b;">(Respeite letras maiusculas e o traco)</span>
                </div>

                <p>Para acessar o portal e consultar seus documentos, guias, impostos e solicitacoes, siga o link abaixo:</p>
                <div style="text-align: center; margin: 24px 0;">
                    <a href="https://app.janiopontes.com.br/portal/login" style="display: inline-block; background-color: #1C3051; color: #ffffff; text-decoration: none; padding: 12px 28px; font-weight: 600; border-radius: 6px; font-size: 15px;">Acessar Portal do Cliente</a>
                </div>

                <hr style="border: 0; border-top: 1px solid #f1f5f9; margin: 24px 0;">
                <p style="font-size: 13px; color: #64748b; margin-bottom: 0;">
                    Este e-mail e automatico. Sempre que precisar gerar nova chave, por favor entre em contato com nosso WhatsApp.
                </p>
            </div>
        </div>
        """

        ok = await email_service.enviar_email(
            para=email, assunto=assunto, corpo_html=corpo_html,
        )
        if ok:
            enviados_com_sucesso.append(email)

    if not enviados_com_sucesso and len(emails_dest) > 0 and not forcar_todos:
        return {
            "ok": True,
            "nenhum_novo": True,
            "message": "Todos os e-mails configurados já possuem chaves de acesso ativas.",
        }

    cliente.chaves_acesso = json.dumps(chaves_map)
    cliente.chave_portal_gerada_em = agora_br()
    db.commit()
    return {
        "ok": True,
        "destinatarios": enviados_com_sucesso,
        "total_destinatarios": len(emails_dest),
    }


# ---------------------------------------------------------------------------
# Client Panorama (Timeline)
# ---------------------------------------------------------------------------

def _formata_dt(dt) -> str:
    if not dt:
        return "N/A"
    if isinstance(dt, str):
        return dt
    return dt.strftime('%d/%m/%Y %H:%M')


def _build_tarefa_evento(t, p, protocolos_utilizados, hoje):
    """Build a single task event dict, merging protocol data when available."""
    has_time = False
    if p and p.data:
        data_evento = p.data
        has_time = True
        protocolos_utilizados.add(p.id)
    else:
        data_evento = (
            datetime.datetime.combine(t.vencimento, datetime.time.min)
            if t.vencimento else hoje.replace(tzinfo=None)
        )

    detalhes = [
        {"label": "Status", "valor": t.status, "cor": "blue"},
        {"label": "Depto", "valor": t.departamento, "cor": "slate"},
    ]
    if t.responsavel:
        detalhes.append({"label": "Responsável", "valor": t.responsavel, "cor": "slate"})
    if t.acao:
        detalhes.append({"label": "Ação", "valor": t.acao, "cor": "slate"})
    if t.protocolo:
        detalhes.append({"label": "Protocolo", "valor": t.protocolo, "cor": "purple"})
    if p:
        if p.email:
            detalhes.append({"label": "Destino", "valor": p.email, "cor": "slate"})
        if p.conf_recto:
            detalhes.append({"label": "Lido em", "valor": _formata_dt(p.conf_recto), "cor": "indigo"})
        if p.wpp_notif:
            detalhes.append({"label": "WPP", "valor": _formata_dt(p.wpp_notif), "cor": "emerald"})

    return {
        "tipo": "tarefa",
        "data": data_evento.isoformat(),
        "has_time": has_time,
        "titulo": f"Tarefa: {t.obrigacao}",
        "detalhes": detalhes,
        "cor": "bg-blue-500",
        "icone": "fa-list-check",
        "linhas": {
            "linha1": {
                "tarefa": t.obrigacao,
                "mes_ano": t.mes_ano,
                "vcto_interno": t.vencimento.strftime('%d/%m/%Y') if t.vencimento else "N/A",
                "vcto_legal": t.vencimento_legal.strftime('%d/%m/%Y') if t.vencimento_legal else "N/A",
                "acao": t.acao or "N/A",
            },
            "linha2": {
                "depto": t.departamento or "N/A",
                "responsavel": t.responsavel or "N/A",
                "destino": p.email if p and p.email else "N/A",
            },
            "linha3": {
                "protocolo": t.protocolo or "N/A",
                "status": t.status or "N/A",
                "data_entrega": _formata_dt(p.data) if p and p.data else "N/A",
                "lido": _formata_dt(p.conf_recto) if p and p.conf_recto else "NÃO",
            },
        },
    }


def _build_historico_evento(h, p, protocolos_utilizados, hoje):
    """Build a single history event dict, merging protocol data when available."""
    has_time = False
    if p and p.data:
        data_evento = p.data
        has_time = True
        protocolos_utilizados.add(p.id)
    else:
        data_evento = (
            datetime.datetime.combine(h.vencimento, datetime.time.min)
            if h.vencimento else hoje.replace(tzinfo=None)
        )

    detalhes = [
        {"label": "Status", "valor": h.status, "cor": "emerald"},
    ]
    if h.status_envio:
        detalhes.append({"label": "Envio", "valor": h.status_envio, "cor": "slate"})
    if h.conf_recto:
        detalhes.append({"label": "Recebido", "valor": _formata_dt(h.conf_recto), "cor": "indigo"})
    if h.protocolo:
        detalhes.append({"label": "Protocolo", "valor": h.protocolo, "cor": "purple"})
    if p:
        if p.email:
            detalhes.append({"label": "Destino", "valor": p.email, "cor": "slate"})
        if p.conf_recto and not h.conf_recto:
            detalhes.append({"label": "Lido em", "valor": _formata_dt(p.conf_recto), "cor": "indigo"})
        if p.wpp_notif:
            detalhes.append({"label": "WPP", "valor": _formata_dt(p.wpp_notif), "cor": "emerald"})

    return {
        "tipo": "historico",
        "data": data_evento.isoformat(),
        "has_time": has_time,
        "titulo": f"Concluída: {h.obrigacao}",
        "detalhes": detalhes,
        "cor": "bg-emerald-500",
        "icone": "fa-check-double",
        "linhas": {
            "linha1": {
                "tarefa": h.obrigacao,
                "mes_ano": h.mes_ano,
                "vcto_interno": h.vencimento.strftime('%d/%m/%Y') if h.vencimento else "N/A",
                "vcto_legal": h.vencimento_legal.strftime('%d/%m/%Y') if getattr(h, 'vencimento_legal', None) else "N/A",
                "acao": h.acao or "N/A",
            },
            "linha2": {
                "depto": h.departamento or "N/A",
                "responsavel": h.responsavel or "N/A",
                "destino": p.email if p and p.email else "N/A",
            },
            "linha3": {
                "protocolo": h.protocolo or "N/A",
                "status": h.status or "N/A",
                "data_entrega": _formata_dt(p.data) if p and p.data else "N/A",
                "lido": (
                    _formata_dt(p.conf_recto) if p and p.conf_recto
                    else (_formata_dt(h.conf_recto) if h.conf_recto else "NÃO")
                ),
            },
        },
    }


def montar_panorama_cliente(db: Session, cliente_id: UUID, dias: int) -> dict | None:
    """Build the full client panorama with events timeline."""
    cliente = db.query(models.Cliente).filter(models.Cliente.id == cliente_id).first()
    if not cliente:
        return None

    nome = cliente.cliente
    hoje = agora_br()
    data_limite = None
    if dias > 0:
        data_limite = (hoje - datetime.timedelta(days=dias)).date()

    # Load protocols for merging
    q_prot = db.query(models.Protocolo).filter(models.Protocolo.cliente_id == cliente_id)
    if data_limite:
        q_prot = q_prot.filter(models.Protocolo.data >= data_limite)

    todos_protocolos = q_prot.all()
    protocolos_dict_prot = {p.protocolo: p for p in todos_protocolos if p.protocolo}
    protocolos_dict_tarefa = {p.id_tarefa: p for p in todos_protocolos if p.id_tarefa}
    protocolos_utilizados: set = set()

    # Pre-load history IDs to avoid task duplication
    q_hist_ids = db.query(models.HistoricoTarefa.id_controle).filter(
        models.HistoricoTarefa.cliente_id == cliente_id,
    ).all()
    hist_ids_set = {r[0] for r in q_hist_ids if r[0]}

    eventos = []

    # --- Tasks ---
    q_tarefas = db.query(models.Tarefa).filter(
        models.Tarefa.cliente_id == cliente_id,
        models.Tarefa.vencimento <= hoje.date(),
    )
    if data_limite:
        q_tarefas = q_tarefas.filter(models.Tarefa.vencimento >= data_limite)
    for t in q_tarefas.all():
        if t.id_controle and t.id_controle in hist_ids_set:
            continue
        p = protocolos_dict_prot.get(t.protocolo) or protocolos_dict_tarefa.get(t.id_controle)
        eventos.append(_build_tarefa_evento(t, p, protocolos_utilizados, hoje))

    # --- History ---
    q_hist = db.query(models.HistoricoTarefa).filter(
        models.HistoricoTarefa.cliente_id == cliente_id,
        models.HistoricoTarefa.vencimento <= hoje.date(),
    )
    if data_limite:
        q_hist = q_hist.filter(models.HistoricoTarefa.vencimento >= data_limite)
    for h in q_hist.all():
        p = protocolos_dict_prot.get(h.protocolo) or protocolos_dict_tarefa.get(h.id_controle)
        eventos.append(_build_historico_evento(h, p, protocolos_utilizados, hoje))

    # --- Protocols (only unmerged) ---
    for p in todos_protocolos:
        if p.id in protocolos_utilizados:
            continue
        dt = p.data if p.data else hoje

        detalhes = [
            {"label": "Obrigação", "valor": p.obrigacao, "cor": "slate"},
            {"label": "Status", "valor": p.status_envio, "cor": "purple"},
            {"label": "Destino", "valor": p.email, "cor": "slate"},
        ]
        if p.conf_recto:
            detalhes.append({"label": "Lido em", "valor": _formata_dt(p.conf_recto), "cor": "indigo"})
        if p.wpp_notif:
            detalhes.append({"label": "WPP", "valor": _formata_dt(p.wpp_notif), "cor": "emerald"})
        if p.responsavel:
            detalhes.append({"label": "Resp", "valor": p.responsavel, "cor": "slate"})

        eventos.append({
            "tipo": "protocolo",
            "data": dt.isoformat(),
            "has_time": True,
            "titulo": f"Protocolo Isolado: {p.protocolo}",
            "detalhes": detalhes,
            "cor": "bg-purple-500",
            "icone": "fa-paper-plane",
            "linhas": {
                "linha1": {
                    "tarefa": p.obrigacao or "N/A",
                    "mes_ano": "N/A",
                    "vcto_interno": "N/A",
                    "vcto_legal": p.vcto_legal.strftime('%d/%m/%Y') if getattr(p, 'vcto_legal', None) else "N/A",
                    "acao": p.acao or "ENVIAR",
                },
                "linha2": {
                    "depto": "N/A",
                    "responsavel": p.responsavel or "N/A",
                    "destino": p.email if p.email else "N/A",
                },
                "linha3": {
                    "protocolo": p.protocolo or "N/A",
                    "status": p.status_envio or "N/A",
                    "data_entrega": _formata_dt(p.data) if p.data else "N/A",
                    "lido": _formata_dt(p.conf_recto) if p.conf_recto else "NÃO",
                },
            },
        })

    # --- Requests (Solicitações) ---
    q_sol = db.query(models.Solicitacao).filter(models.Solicitacao.cliente_id == cliente_id)
    if data_limite:
        q_sol = q_sol.filter(models.Solicitacao.data >= data_limite)
    for s in q_sol.all():
        dt = s.data if s.data else hoje

        detalhes = [
            {"label": "Status", "valor": s.status, "cor": "amber"},
            {"label": "Avisos", "valor": str(s.qtd_avisos), "cor": "slate"},
        ]
        if s.data_envio:
            detalhes.append({"label": "Enviado", "valor": _formata_dt(s.data_envio), "cor": "indigo"})
        if s.ultima_cobranca:
            detalhes.append({"label": "Última Cobrança", "valor": _formata_dt(s.ultima_cobranca), "cor": "slate"})
        if s.responsavel:
            detalhes.append({"label": "Resp", "valor": s.responsavel, "cor": "slate"})

        eventos.append({
            "tipo": "solicitacao",
            "data": dt.isoformat(),
            "has_time": True,
            "titulo": f"Solicitação: {s.id_legado or 'N/A'}",
            "detalhes": detalhes,
            "cor": "bg-amber-500",
            "icone": "fa-file-signature",
        })

    eventos.sort(key=lambda x: x["data"], reverse=True)
    return {"ok": True, "cliente": nome, "eventos": eventos}
