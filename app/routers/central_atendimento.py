from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from typing import Optional, Dict
from sqlalchemy.orm import Session
import logging
import re

from app.database import get_db
from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service
from app.models.cliente import Cliente
from app.models.usuario import Usuario
from app.models.equipe import Equipe, UsuarioEquipe
from app.models.resposta_rapida import RespostaRapida
from app.models.contato import Contato
from app.api.deps import get_user_from_cookie

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/central", tags=["Central de Atendimento Headless"])


class ResponderRequest(BaseModel):
    content: str
    is_private: bool = False
    template_name: Optional[str] = None


class StatusRequest(BaseModel):
    status: str  # "open", "resolved", "pending"


class TransferirRequest(BaseModel):
    target_area: str  # DIRETORIA, SOCIETARIO, PESSOAL, FISCAL, CONTABIL


class RespostaRapidaSchema(BaseModel):
    atalho: str
    titulo: str
    conteudo: str


class ContatoSchema(BaseModel):
    nome: str
    telefone: str
    email: Optional[str] = None
    cargo_funcao: Optional[str] = None
    tipo: Optional[str] = "CLIENTE_VINCULADO"
    cliente_id: Optional[str] = None
    observacoes: Optional[str] = None


class IniciarConversaSchema(BaseModel):
    area: str  # ex: "COMERCIAL", "SOCIETARIO", "PESSOAL", "FISCAL", "CONTABIL", "DIRETORIA"
    contato_id: Optional[str] = None
    telefone: Optional[str] = None
    nome: Optional[str] = None
    template_name: str
    template_params: Optional[list] = []



MAPA_NOMES_AREAS = {
    "DIRETORIA": "Diretoria",
    "SOCIETARIO": "Societário",
    "PESSOAL": "Pessoal",
    "FISCAL": "Fiscal",
    "CONTABIL": "Contábil"
}


def _obter_usuario_atual(request: Request, db: Session) -> Optional[Usuario]:
    """Tenta obter o usuário atual via cookie ou retorna primeiro usuário ativo se dev/fallback."""
    user = get_user_from_cookie(request, db)
    if user:
        return user
    # Fallback para desenvolvimento / ambiente local com bypass RLS seguro
    try:
        from sqlalchemy import text
        db.rollback()
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        return db.query(Usuario).filter(Usuario.ativo == True).first()
    except Exception:
        return db.query(Usuario).filter(Usuario.ativo == True).first()


def _obter_contas_permitidas_usuario(user: Optional[Usuario], db: Session) -> Dict[str, int]:
    """
    Retorna o dicionário {AREA_KEY: ACCOUNT_ID} ao qual o usuário possui permissão de acesso.
    Usuários ADMIN/MASTER acessam todas as contas.
    Usuários comuns acessam apenas as contas associadas aos seus departamentos (Equipe).
    """
    if not user or user.nivel in ("ADMIN", "MASTER"):
        return settings.CHATWOOT_AREA_ACCOUNTS

    # Buscar departamentos do usuário nas equipes
    equipes_user = db.query(Equipe.departamento).join(
        UsuarioEquipe, UsuarioEquipe.equipe_id == Equipe.id
    ).filter(UsuarioEquipe.usuario_id == user.id).all()

    deps_user = set(eq[0].upper() for eq in equipes_user if eq[0])

    # Filtrar contas permitidas
    contas_permitidas = {}
    for area_key, acc_id in settings.CHATWOOT_AREA_ACCOUNTS.items():
        if area_key in deps_user or area_key == "DIRETORIA":  # Diretoria visível ou conforme vínculo
            contas_permitidas[area_key] = acc_id

    # Caso o usuário não tenha equipe associada ainda, libera as contas para não bloquear operação
    if not contas_permitidas:
        return settings.CHATWOOT_AREA_ACCOUNTS

    return contas_permitidas


# ==========================================
# ENDPOINTS DE RESPOSTAS RÁPIDAS (POR USUÁRIO)
# ==========================================

@router.get("/respostas-rapidas")
def listar_respostas_rapidas(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Lista todas as respostas rápidas registradas pelo usuário logado.
    """
    user = _obter_usuario_atual(request, db)
    if not user:
        return {"status": "success", "respostas": []}

    respostas = db.query(RespostaRapida).filter(RespostaRapida.usuario_id == user.id).all()
    return {
        "status": "success",
        "respostas": [
            {
                "id": str(r.id),
                "atalho": r.atalho,
                "titulo": r.titulo,
                "conteudo": r.conteudo
            }
            for r in respostas
        ]
    }


@router.post("/respostas-rapidas")
def criar_resposta_rapida(
    payload: RespostaRapidaSchema,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Cria uma nova resposta rápida para o usuário logado.
    """
    user = _obter_usuario_atual(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Usuário não autenticado")

    atalho = payload.atalho.strip()
    if not atalho.startswith("/"):
        atalho = f"/{atalho}"

    nova_resposta = RespostaRapida(
        tenant_id=user.tenant_id,
        usuario_id=user.id,
        atalho=atalho,
        titulo=payload.titulo.strip(),
        conteudo=payload.conteudo.strip()
    )
    db.add(nova_resposta)
    db.commit()
    db.refresh(nova_resposta)

    return {
        "status": "success",
        "resposta": {
            "id": str(nova_resposta.id),
            "atalho": nova_resposta.atalho,
            "titulo": nova_resposta.titulo,
            "conteudo": nova_resposta.conteudo
        }
    }


@router.put("/respostas-rapidas/{id}")
def atualizar_resposta_rapida(
    id: str,
    payload: RespostaRapidaSchema,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Atualiza uma resposta rápida existente do usuário.
    """
    user = _obter_usuario_atual(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Usuário não autenticado")

    resp_obj = db.query(RespostaRapida).filter(
        RespostaRapida.id == id,
        RespostaRapida.usuario_id == user.id
    ).first()

    if not resp_obj:
        raise HTTPException(status_code=404, detail="Resposta rápida não encontrada")

    atalho = payload.atalho.strip()
    if not atalho.startswith("/"):
        atalho = f"/{atalho}"

    resp_obj.atalho = atalho
    resp_obj.titulo = payload.titulo.strip()
    resp_obj.conteudo = payload.conteudo.strip()
    db.commit()

    return {"status": "success", "message": "Resposta rápida atualizada com sucesso"}


@router.delete("/respostas-rapidas/{id}")
def deletar_resposta_rapida(
    id: str,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Exclui uma resposta rápida do usuário.
    """
    user = _obter_usuario_atual(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Usuário não autenticado")

    resp_obj = db.query(RespostaRapida).filter(
        RespostaRapida.id == id,
        RespostaRapida.usuario_id == user.id
    ).first()

    if not resp_obj:
        raise HTTPException(status_code=404, detail="Resposta rápida não encontrada")

    db.delete(resp_obj)
    db.commit()

    return {"status": "success", "message": "Resposta rápida excluída"}


# ==========================================
# ENDPOINTS DE GESTÃO DE CONTATOS
# ==========================================

@router.get("/contatos")
def listar_contatos(
    request: Request,
    tipo: Optional[str] = None,
    query: Optional[str] = None,
    cliente_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Lista os contatos cadastrados no SaaS com filtros por tipo, busca ou cliente_id.
    """
    q = db.query(Contato)
    if tipo and tipo != "TODOS":
        q = q.filter(Contato.tipo == tipo)
    if cliente_id:
        q = q.filter(Contato.cliente_id == cliente_id)
    if query:
        term = f"%{query.strip()}%"
        q = q.filter((Contato.nome.ilike(term)) | (Contato.telefone.ilike(term)) | (Contato.email.ilike(term)))

    contatos = q.order_by(Contato.nome.asc()).all()
    clientes = db.query(Cliente).filter(Cliente.status == "ATIVO").all()
    mapa_clientes = {str(c.id): c.cliente for c in clientes}

    res = []
    for ct in contatos:
        c_nome = mapa_clientes.get(str(ct.cliente_id)) if ct.cliente_id else None
        res.append({
            "id": str(ct.id),
            "nome": ct.nome,
            "telefone": ct.telefone,
            "email": ct.email or "",
            "cargo_funcao": ct.cargo_funcao or "",
            "tipo": ct.tipo or "CLIENTE_VINCULADO",
            "cliente_id": str(ct.cliente_id) if ct.cliente_id else None,
            "cliente_nome": c_nome,
            "observacoes": ct.observacoes or ""
        })

    return {"status": "success", "contatos": res}


@router.post("/contatos")
def criar_contato(
    payload: ContatoSchema,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Cadastra um novo contato (vinculado a um cliente ou avulso).
    """
    user = _obter_usuario_atual(request, db)
    tenant_id = user.tenant_id if user else None

    digits = re.sub(r'[^0-9]', '', payload.telefone)
    if not digits:
        raise HTTPException(status_code=400, detail="Número de telefone inválido")

    c_id = payload.cliente_id if (payload.cliente_id and payload.cliente_id.strip()) else None

    novo_contato = Contato(
        nome=payload.nome.strip(),
        telefone=payload.telefone.strip(),
        email=payload.email.strip() if payload.email else None,
        cargo_funcao=payload.cargo_funcao.strip() if payload.cargo_funcao else None,
        tipo=payload.tipo if payload.tipo else "CLIENTE_VINCULADO",
        cliente_id=c_id,
        observacoes=payload.observacoes.strip() if payload.observacoes else None,
        tenant_id=tenant_id
    )

    db.add(novo_contato)
    db.commit()
    db.refresh(novo_contato)

    return {
        "status": "success",
        "contato": {
            "id": str(novo_contato.id),
            "nome": novo_contato.nome,
            "telefone": novo_contato.telefone,
            "email": novo_contato.email or "",
            "cargo_funcao": novo_contato.cargo_funcao or "",
            "tipo": novo_contato.tipo,
            "cliente_id": str(novo_contato.cliente_id) if novo_contato.cliente_id else None,
            "observacoes": novo_contato.observacoes or ""
        }
    }


@router.put("/contatos/{id}")
def atualizar_contato(
    id: str,
    payload: ContatoSchema,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Atualiza dados de um contato existente.
    """
    ct = db.query(Contato).filter(Contato.id == id).first()
    if not ct:
        raise HTTPException(status_code=404, detail="Contato não encontrado")

    c_id = payload.cliente_id if (payload.cliente_id and payload.cliente_id.strip()) else None

    ct.nome = payload.nome.strip()
    ct.telefone = payload.telefone.strip()
    ct.email = payload.email.strip() if payload.email else None
    ct.cargo_funcao = payload.cargo_funcao.strip() if payload.cargo_funcao else None
    ct.tipo = payload.tipo if payload.tipo else "CLIENTE_VINCULADO"
    ct.cliente_id = c_id
    ct.observacoes = payload.observacoes.strip() if payload.observacoes else None

    db.commit()
    return {"status": "success", "message": "Contato atualizado com sucesso"}


@router.delete("/contatos/{id}")
def deletar_contato(
    id: str,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Exclui um contato do sistema.
    """
    ct = db.query(Contato).filter(Contato.id == id).first()
    if not ct:
        raise HTTPException(status_code=404, detail="Contato não encontrado")

    db.delete(ct)
    db.commit()
    return {"status": "success", "message": "Contato excluído com sucesso"}


# ==========================================
# ENDPOINTS PRINCIPAIS DA CENTRAL DE ATENDIMENTO
# ==========================================

@router.get("/conversas")
async def listar_conversas(
    request: Request,
    area: Optional[str] = "ALL",
    status_filter: Optional[str] = "open",
    query: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Lista conversas filtradas respeitando as permissões do usuário logado.
    """
    user = _obter_usuario_atual(request, db)
    contas_permitidas = _obter_contas_permitidas_usuario(user, db)

    # Determinar quais contas consultar
    if area and area.upper() in contas_permitidas:
        target_accounts = {area.upper(): contas_permitidas[area.upper()]}
    else:
        target_accounts = contas_permitidas

    all_conversations = []
    statuses_to_fetch = [status_filter] if status_filter not in ("open", "all") else (["open", "pending"] if status_filter == "open" else ["all"])

    for area_key, acc_id in target_accounts.items():
        try:
            seen_ids = set()
            for st_param in statuses_to_fetch:
                resp = await chatwoot_service._request("GET", f"conversations?status={st_param}", account_id=acc_id)
                if resp and "data" in resp and resp["data"].get("payload"):
                    payload_convs = resp["data"]["payload"]
                    for conv in payload_convs:
                        conv_id = conv.get("id")
                        if conv_id in seen_ids:
                            continue
                        seen_ids.add(conv_id)

                        c_status = conv.get("status")
                        if status_filter == "open" and c_status not in ("open", "pending"):
                            continue
                        elif status_filter != "all" and status_filter != "open" and c_status != status_filter:
                            continue

                        meta = conv.get("meta", {})
                        sender = meta.get("sender", {})
                        sender_name = sender.get("name") or "Cliente WhatsApp"
                        sender_phone = sender.get("phone_number") or ""
                        
                        # Filtro de busca simples por texto
                        if query and query.strip():
                            q = query.strip().lower()
                            n = sender_name.lower()
                            p = sender_phone.lower()
                            if q not in n and q not in p:
                                continue

                        # Extrair última mensagem
                        last_msg_content = ""
                        last_msg_time = conv.get("last_activity_at") or conv.get("timestamp") or 0
                        messages = conv.get("messages", [])
                        if messages:
                            last_m = messages[-1]
                            last_msg_content = last_m.get("content") or ""

                        all_conversations.append({
                            "id": conv.get("id"),
                            "uuid": conv.get("uuid"),
                            "account_id": acc_id,
                            "inbox_id": conv.get("inbox_id"),
                            "area_key": area_key,
                            "area_nome": MAPA_NOMES_AREAS.get(area_key, area_key.capitalize()),
                            "status": c_status,
                            "unread_count": conv.get("unread_count", 0),
                            "can_reply": conv.get("can_reply", True),
                            "created_at": conv.get("created_at"),
                            "last_activity_at": last_msg_time,
                            "client_name": sender_name,
                            "client_phone": sender_phone,
                            "client_avatar": sender.get("thumbnail") or sender.get("avatar_url") or "",
                            "client_email": sender.get("email"),
                            "contact_id": sender.get("id"),
                            "last_message": last_msg_content,
                            "labels": conv.get("labels", []),
                            "assignee": conv.get("meta", {}).get("assignee") or conv.get("assignee")
                        })
        except Exception as e:
            logger.error(f"[CENTRAL API] Erro ao listar conversas da conta {acc_id} ({area_key}): {e}")

    # Ordenar por última atividade decrescente
    all_conversations.sort(key=lambda x: x.get("last_activity_at") or 0, reverse=True)

    # Calcular contagem de conversas por área (counts_per_area) em todas as contas permitidas
    counts_per_area = {"ALL": 0}
    for k in contas_permitidas.keys():
        counts_per_area[k] = 0

    for area_key, acc_id in contas_permitidas.items():
        try:
            resp_c = await chatwoot_service._request("GET", "conversations?status=open", account_id=acc_id)
            if resp_c and "data" in resp_c and resp_c["data"].get("payload"):
                cnt = len(resp_c["data"]["payload"])
                counts_per_area[area_key] = cnt
                counts_per_area["ALL"] += cnt
        except Exception:
            pass

    # Retorna também as áreas permitidas com contagens dinâmicas
    areas_permitidas = [
        {
            "key": k,
            "nome": MAPA_NOMES_AREAS.get(k, k.capitalize()),
            "count": counts_per_area.get(k, 0)
        }
        for k in contas_permitidas.keys()
    ]

    return {
        "status": "success",
        "conversations": all_conversations,
        "areas_permitidas": areas_permitidas,
        "counts_per_area": counts_per_area,
        "user_name": user.nome if user else "Atendente",
        "is_admin": user.nivel in ("ADMIN", "MASTER") if user else True
    }


@router.get("/conversas/{account_id}/{conversation_id}/mensagens")
async def obter_mensagens_conversa(account_id: int, conversation_id: int):
    """
    Retorna o histórico detalhado de mensagens de uma conversa específica.
    """
    resp = await chatwoot_service.get_conversation_messages(conversation_id, account_id=account_id)
    if not resp:
        return {"status": "success", "payload": []}
        
    messages_list = resp if isinstance(resp, list) else resp.get("payload", [])
    
    formatted_messages = []
    if isinstance(messages_list, list):
        for msg in sorted(messages_list, key=lambda m: m.get("id", 0)):
            sender_info = msg.get("sender") or {}
            sender_type = msg.get("sender_type") or ("User" if msg.get("message_type") == 1 else "Contact")
            content_attrs = msg.get("content_attributes") or {}
            custom_sender_name = content_attrs.get("sender_name")
            
            formatted_messages.append({
                "id": msg.get("id"),
                "content": msg.get("content") or "",
                "message_type": msg.get("message_type"),  # 0=incoming, 1=outgoing, 2=activity, 3=template
                "private": msg.get("private", False),
                "created_at": msg.get("created_at"),
                "status": msg.get("status"),
                "content_attributes": content_attrs,
                "sender": {
                    "id": sender_info.get("id"),
                    "name": custom_sender_name or sender_info.get("name") or ("Atendente" if msg.get("message_type") == 1 else "Cliente"),
                    "avatar": sender_info.get("avatar_url") or sender_info.get("thumbnail") or "",
                    "type": sender_type
                }
            })

    return {"status": "success", "payload": formatted_messages}


@router.post("/conversas/{account_id}/{conversation_id}/responder")
async def responder_conversa(account_id: int, conversation_id: int, payload: ResponderRequest, request: Request, db: Session = Depends(get_db)):
    """
    Envia uma mensagem pública (WhatsApp) ou Nota Privada interna vinculando ao atendente logado no SaaS.
    """
    if not payload.content or not payload.content.strip():
        raise HTTPException(status_code=400, detail="Conteúdo da mensagem não pode ser vazio")

    user = _obter_usuario_atual(request, db)
    agent_id = None
    if user and user.email:
        agent_id = await chatwoot_service.get_agent_by_email(user.email, account_id=account_id)

    msg_data = {
        "content": payload.content.strip(),
        "message_type": "outgoing",
        "private": payload.is_private,
        "content_attributes": {
            "sender_name": user.nome if user else "Atendente"
        }
    }
    if agent_id:
        msg_data["user_id"] = agent_id

    result = await chatwoot_service._request(
        method="POST",
        endpoint=f"conversations/{conversation_id}/messages",
        data=msg_data,
        account_id=account_id
    )

    if result and result.get("id"):
        if not payload.is_private and agent_id:
            await chatwoot_service.assign_to_agent_id(conversation_id, agent_id, account_id=account_id)
        return {"status": "success", "message_id": result.get("id"), "private": payload.is_private}
    
    raise HTTPException(status_code=500, detail="Falha ao enviar mensagem no Chatwoot")


@router.post("/conversas/{account_id}/{conversation_id}/status")
async def alterar_status_conversa(account_id: int, conversation_id: int, payload: StatusRequest):
    """
    Altera o status da conversa (open, resolved, pending).
    Se encerrado (resolved) em uma conta de área, sincroniza o encerramento da Conta 1.
    """
    sucesso = await chatwoot_service.toggle_conversation_status(conversation_id, status=payload.status, account_id=account_id)
    if sucesso:
        if payload.status == "resolved" and account_id != settings.CHATWOOT_ACCOUNT_ID:
            from app.routers.webhook import sincronizar_encerramento_de_conversa
            conv_details = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
            if conv_details:
                mock_payload = {
                    "event": "conversation_status_changed",
                    "account": {"id": account_id},
                    "conversation": conv_details.get("payload", conv_details),
                    "status": "resolved"
                }
                await sincronizar_encerramento_de_conversa(mock_payload)
        return {"status": "success", "new_status": payload.status}
        
    raise HTTPException(status_code=500, detail="Falha ao alterar status da conversa no Chatwoot")


@router.post("/conversas/{account_id}/{conversation_id}/transferir")
async def transferir_conversa(account_id: int, conversation_id: int, payload: TransferirRequest):
    """
    Transfere a conversa para outro setor (DIRETORIA, SOCIETARIO, PESSOAL, FISCAL, CONTABIL).
    """
    target_area = payload.target_area.upper().strip()
    if target_area not in settings.CHATWOOT_AREA_ACCOUNTS:
        raise HTTPException(status_code=400, detail=f"Área '{target_area}' é inválida.")

    tag = f"transferir_{target_area.lower()}"
    
    # Adicionar a etiqueta de transferência na conversa
    await chatwoot_service.add_conversation_labels(conversation_id, [tag], account_id=account_id)
    
    # Invocar o relé de transferência no webhook
    from app.routers.webhook import processar_transferencia_entre_contas
    conv_details = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
    if conv_details:
        c_data = conv_details.get("payload", conv_details)
        c_data["labels"] = [tag]
        mock_payload = {
            "event": "conversation_updated",
            "account": {"id": account_id},
            "conversation": c_data
        }
        await processar_transferencia_entre_contas(mock_payload)
        return {"status": "success", "target_area": target_area}

    raise HTTPException(status_code=500, detail="Falha ao processar transferência")


@router.get("/templates/{account_id}")
async def listar_templates_meta(account_id: str):
    """
    Retorna os templates/modelos oficiais APROVADOS no Meta WhatsApp Cloud API para a empresa.
    """
    templates_oficiais = [
        {
            "name": "primeiro_contato",
            "label": "👋 Primeiro Contato / Atualização de Cadastro",
            "category": "UTILITY",
            "language": "pt_BR",
            "body": "Olá, {{1}}! Tudo bem? Aqui é da Janio Pontes Contabilidade. Estamos atualizando nosso WhatsApp para facilitar o atendimento e o envio de documentos. Por favor, responda com um 'OK' para confirmarmos este número como seu canal oficial de suporte."
        },
        {
            "name": "entrega_documento",
            "label": "📄 Entrega de Documento / Certidão no Portal",
            "category": "UTILITY",
            "language": "pt_BR",
            "body": "Olá, *{{1}}*! 👋 Informamos que o documento *{{2}}* está disponível para consulta no seu Portal do Cliente. Acesse pelo botão abaixo para visualizar e baixar. *Janio Pontes Contabilidade*"
        },
        {
            "name": "vencimento_impostos",
            "label": "⚠️ Lembrete de Vencimento de Impostos",
            "category": "UTILITY",
            "language": "pt_BR",
            "body": "Prezado cliente {{1}}. Comunicamos que o documento de arrecadação fiscal enviado anteriormente possui vencimento programado para a data de hoje. Solicitamos a verificação para evitar a incidência de encargos operacionais. Atenciosamente, Janio Pontes Contabilidade."
        },
        {
            "name": "automatico_protocolos",
            "label": "📋 Notificação de Documentos/Protocolos Pendentes",
            "category": "UTILITY",
            "language": "pt_BR",
            "body": "Prezado cliente {{1}}. A Janio Pontes Contabilidade informa que você possui {{2}} novo(s) documento(s) pendente(s) de leitura no seu portal. Verifique seu e-mail para conferir. Em caso de dúvidas, responda esta mensagem."
        },
        {
            "name": "customer_satisfaction_survey_1_4",
            "label": "✅ Encerramento de Atendimento",
            "category": "UTILITY",
            "language": "pt_BR",
            "body": "Agradecemos o seu contato! Esta conversa foi encerrada. Se precisar de algo mais, basta nos enviar uma nova mensagem por aqui."
        },
        {
            "name": "customer_satisfaction_survey_1_3",
            "label": "⭐ Pesquisa de Qualidade e Avaliação",
            "category": "UTILITY",
            "language": "pt_BR",
            "body": "Prezado Cliente, chamado encerrado. Para o controle de nossa qualidade, avalie este atendimento."
        }
    ]
    return {"status": "success", "templates": templates_oficiais}


@router.get("/cliente-info")
async def obter_raio_x_cliente(phone: Optional[str] = None, db: Session = Depends(get_db)):
    """
    Busca no banco PostgreSQL a resolução de contato/cliente pelo telefone.
    1. Busca na tabela `contatos`
    2. Fallback para tabela `clientes`
    3. Se não cadastrado, retorna lista de clientes para vinculo/cadastro rápido
    """
    if not phone:
        return {"status": "not_found", "message": "Telefone não informado"}

    digits_phone = re.sub(r'[^0-9]', '', phone)
    if not digits_phone:
        return {"status": "not_found", "message": "Telefone inválido"}

    # 1. Busca na tabela Contatos
    contatos = db.query(Contato).all()
    target_contato = None
    for ct in contatos:
        if ct.telefone:
            ct_digits = re.sub(r'[^0-9]', '', ct.telefone)
            if ct_digits and (ct_digits == digits_phone or ct_digits.endswith(digits_phone[-8:]) or digits_phone.endswith(ct_digits[-8:])):
                target_contato = ct
                break

    if target_contato:
        target_cliente = None
        if target_contato.cliente_id:
            target_cliente = db.query(Cliente).filter(Cliente.id == target_contato.cliente_id).first()

        cliente_payload = None
        if target_cliente:
            cliente_payload = {
                "id": str(target_cliente.id),
                "razao_social": target_cliente.cliente,
                "nome_fantasia": target_cliente.nome_fantasia or target_cliente.cliente,
                "cnpj": target_cliente.cnpj or "Não informado",
                "responsavel": target_cliente.responsavel or "Não informado",
                "email": target_cliente.email or "Não informado",
                "telefone": target_cliente.telefone or phone,
                "regime": target_cliente.regime or "Simples Nacional",
                "status": target_cliente.status or "ATIVO",
                "pasta_drive": target_cliente.pasta_drive or "#",
                "setor_fiscal": target_cliente.fiscal or "Padrão",
                "setor_pessoal": target_cliente.pessoal or "Padrão",
                "setor_contabil": target_cliente.contabil or "Padrão",
                "setor_societario": target_cliente.societario or "Padrão",
            }

        return {
            "status": "success",
            "contato": {
                "id": str(target_contato.id),
                "nome": target_contato.nome,
                "telefone": target_contato.telefone,
                "email": target_contato.email or "",
                "cargo_funcao": target_contato.cargo_funcao or "Não informado",
                "tipo": target_contato.tipo or "CLIENTE_VINCULADO",
                "cliente_id": str(target_contato.cliente_id) if target_contato.cliente_id else None,
                "observacoes": target_contato.observacoes or ""
            },
            "cliente": cliente_payload
        }

    # 2. Fallback: Busca na tabela Clientes
    clientes = db.query(Cliente).filter(Cliente.status == "ATIVO").all()
    target_cliente = None
    for c in clientes:
        if c.telefone:
            c_digits = re.sub(r'[^0-9]', '', c.telefone)
            if c_digits and (c_digits == digits_phone or c_digits.endswith(digits_phone[-8:]) or digits_phone.endswith(c_digits[-8:])):
                target_cliente = c
                break

    if target_cliente:
        return {
            "status": "success",
            "contato": None,
            "cliente": {
                "id": str(target_cliente.id),
                "razao_social": target_cliente.cliente,
                "nome_fantasia": target_cliente.nome_fantasia or target_cliente.cliente,
                "cnpj": target_cliente.cnpj or "Não informado",
                "responsavel": target_cliente.responsavel or "Não informado",
                "email": target_cliente.email or "Não informado",
                "telefone": target_cliente.telefone or phone,
                "regime": target_cliente.regime or "Simples Nacional",
                "status": target_cliente.status or "ATIVO",
                "pasta_drive": target_cliente.pasta_drive or "#",
                "setor_fiscal": target_cliente.fiscal or "Padrão",
                "setor_pessoal": target_cliente.pessoal or "Padrão",
                "setor_contabil": target_cliente.contabil or "Padrão",
                "setor_societario": target_cliente.societario or "Padrão",
            }
        }

    # 3. Não localizado: Retorna status not_found com a lista de clientes para vínculo rápido
    lista_clientes_simplificada = [
        {"id": str(cl.id), "nome": cl.cliente, "cnpj": cl.cnpj or ""} for cl in clientes[:100]
    ]

    return {
        "status": "not_found",
        "message": "Telefone não localizado na base de contatos",
        "phone": phone,
        "clientes_disponiveis": lista_clientes_simplificada
    }


@router.post("/contatos/importar-chatwoot")
async def importar_contatos_chatwoot(request: Request, db: Session = Depends(get_db)):
    """
    Importa/Sincroniza todos os contatos existentes do Chatwoot (iniciando pela Conta Principal 1
    e demais contas de departamentos) para a base unificada PostgreSQL de Contatos.
    """
    user = _obter_usuario_atual(request, db)
    contas = _obter_contas_permitidas_usuario(user, db)

    total_processados = 0
    criados = 0
    atualizados = 0
    tenant_id = user.tenant_id if user else None

    # 1. Carregar contatos já existentes na base PostgreSQL local para mapa de deduplicação em memória
    contatos_db = db.query(Contato).all()
    mapa_contatos = {}

    def _obter_chave_tel(tel: str) -> Optional[str]:
        if not tel:
            return None
        d = re.sub(r'[^0-9]', '', str(tel))
        if len(d) >= 8:
            return d[-8:]  # Utilizar últimos 8 dígitos para deduplicação precisa
        return d if d else None

    for ct in contatos_db:
        key = _obter_chave_tel(ct.telefone)
        if key:
            mapa_contatos[key] = ct

    # Priorizar Conta Principal (Account ID 1 ou menor ID) no início da fila
    contas_ordenadas = sorted(contas.items(), key=lambda x: 0 if x[1] == settings.CHATWOOT_ACCOUNT_ID else x[1])

    for area_key, acc_id in contas_ordenadas:
        contacts_cw = await chatwoot_service.list_all_contacts(account_id=acc_id)
        for cw in contacts_cw:
            name = cw.get("name") or "Contato Chatwoot"
            phone = cw.get("phone_number") or (cw.get("additional_attributes") or {}).get("phone_number") or cw.get("identifier")
            email = cw.get("email")

            if not phone:
                continue

            digits = re.sub(r'[^0-9]', '', str(phone))
            if not digits or len(digits) < 8:
                continue

            total_processados += 1
            key = _obter_chave_tel(digits)

            existente = mapa_contatos.get(key) if key else None

            if existente:
                modificado = False
                if email and not existente.email and "@" in str(email):
                    existente.email = str(email)
                    modificado = True
                if name and (not existente.nome or existente.nome in ("Sem Nome", "Contato Chatwoot")):
                    existente.nome = str(name)
                    modificado = True
                if modificado:
                    atualizados += 1
            else:
                novo_contato = Contato(
                    tenant_id=tenant_id,
                    nome=str(name),
                    telefone=str(phone),
                    email=str(email) if email and "@" in str(email) else None,
                    tipo="AVULSO",
                    cargo_funcao="Importado do Chatwoot",
                    observacoes=f"Importado da conta {area_key} ({acc_id}) no Chatwoot"
                )
                db.add(novo_contato)
                if key:
                    mapa_contatos[key] = novo_contato
                criados += 1

    db.commit()

    return {
        "status": "success",
        "message": f"Sincronização concluída com sucesso! Criados: {criados}, Atualizados: {atualizados}, Total validados: {total_processados}",
        "criados": criados,
        "atualizados": atualizados,
        "total_processados": total_processados
    }


@router.post("/iniciar-conversa")
async def iniciar_conversa_outbound(data: IniciarConversaSchema, request: Request, db: Session = Depends(get_db)):
    """
    Inicia ativamente uma nova conversa (outbound) no Chatwoot enviando obrigatoriamente um template aprovado.
    """
    user = _obter_usuario_atual(request, db)
    contas = _obter_contas_permitidas_usuario(user, db)

    area_key = data.area.upper()
    if area_key not in contas:
        target_account = list(contas.values())[0] if contas else settings.CHATWOOT_ACCOUNT_ID
        target_inbox = settings.CHATWOOT_INBOX_ID
    else:
        target_account = contas[area_key]
        target_inbox = settings.CHATWOOT_AREA_INBOXES.get(area_key, settings.CHATWOOT_INBOX_ID)

    nome_target = data.nome or "Cliente/Contato"
    phone_target = data.telefone
    email_target = None

    # Se informado contato_id, resolver dados do banco
    if data.contato_id:
        ct = db.query(Contato).filter(Contato.id == data.contato_id).first()
        if ct:
            nome_target = ct.nome
            phone_target = ct.telefone
            email_target = ct.email

    if not phone_target:
        raise HTTPException(status_code=400, detail="É necessário informar um número de telefone ou selecionar um contato válido.")

    # Validação estrita: mensagem inicial via template é OBRIGATÓRIA
    if not data.template_name:
        raise HTTPException(status_code=400, detail="A mensagem inicial deve ser obrigatoriamente um template aprovado do WhatsApp.")

    # 1. Obter/Criar contato no Chatwoot com o inbox_id correto do departamento
    contact_id = await chatwoot_service.get_or_create_contact(
        name=nome_target,
        email=email_target or f"contato_{re.sub(r'[^0-9]', '', phone_target)}@janiopontes.com.br",
        phone_number=phone_target,
        account_id=target_account,
        inbox_id=target_inbox
    )
    if not contact_id:
        raise HTTPException(status_code=500, detail="Falha ao sincronizar/criar contato na conta de atendimento.")

    # 2. Obter/Criar conversa no Chatwoot no inbox_id correto do departamento
    conversation_id = await chatwoot_service.get_or_create_conversation(
        contact_id=contact_id,
        account_id=target_account,
        inbox_id=target_inbox
    )
    if not conversation_id:
        raise HTTPException(status_code=500, detail="Falha ao abrir nova conversa no canal de atendimento.")

    # Se a conversa for iniciada em um departamento (Contas 2 a 6), garante trava na Conta 1 para desativar o Typebot
    if target_account != settings.CHATWOOT_ACCOUNT_ID:
        try:
            main_contact_id = await chatwoot_service.get_or_create_contact(
                name=nome_target,
                email=email_target or f"contato_{re.sub(r'[^0-9]', '', phone_target)}@janiopontes.com.br",
                phone_number=phone_target,
                account_id=settings.CHATWOOT_ACCOUNT_ID,
                inbox_id=settings.CHATWOOT_INBOX_ID
            )
            if main_contact_id:
                main_conv_id = await chatwoot_service.get_or_create_conversation(
                    contact_id=main_contact_id,
                    account_id=settings.CHATWOOT_ACCOUNT_ID,
                    inbox_id=settings.CHATWOOT_INBOX_ID
                )
                if main_conv_id:
                    await chatwoot_service.assign_to_default_agent(main_conv_id, account_id=settings.CHATWOOT_ACCOUNT_ID)
                    await chatwoot_service.add_conversation_labels(main_conv_id, ["sistema", "proativo"], account_id=settings.CHATWOOT_ACCOUNT_ID)
        except Exception as e:
            logger.warning(f"[OUTBOUND CONTA 1 SYNC] Falha ao registrar trava em Conta 1: {e}")

    # Fallback automático: se o parâmetro 1 estiver em branco, utiliza o Nome do Contato
    params_envio = data.template_params or []
    if not params_envio or not any(str(p).strip() for p in params_envio):
        params_envio = [nome_target]

    # 3. Enviar template obrigatório
    enviado = await chatwoot_service.send_template_notification(
        name=nome_target,
        email=email_target or f"contato_{re.sub(r'[^0-9]', '', phone_target)}@janiopontes.com.br",
        template_name=data.template_name,
        phone_number=phone_target,
        template_params=params_envio,
        agent_email=user.email if user else None,
        agent_name=user.nome if user else None,
        account_id=target_account,
        inbox_id=target_inbox
    )

    if not enviado:
        logger.warning(f"O template '{data.template_name}' pode ter falhado no envio, mas a conversa {conversation_id} foi iniciada.")

    return {
        "status": "success",
        "message": f"Conversa iniciada com sucesso via template '{data.template_name}'.",
        "conversation_id": conversation_id,
        "account_id": target_account,
        "contact_id": contact_id
    }

