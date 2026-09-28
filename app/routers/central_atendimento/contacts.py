from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from typing import Optional
import logging
import re

from app.database import get_db
from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service
from app.models.cliente import Cliente
from app.models.contato import Contato
from .schemas import ContatoSchema, IniciarConversaSchema
from .helpers import _obter_usuario_atual, _obter_contas_permitidas_usuario

logger = logging.getLogger(__name__)
router = APIRouter()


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
    if c_id:
        try:
            import uuid
            c_id = uuid.UUID(str(c_id))
        except Exception:
            pass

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
    import uuid
    try:
        target_id = uuid.UUID(str(id))
    except Exception:
        target_id = id

    ct = db.query(Contato).filter(Contato.id == target_id).first()
    if not ct:
        raise HTTPException(status_code=404, detail="Contato não encontrado")

    c_id = payload.cliente_id if (payload.cliente_id and payload.cliente_id.strip()) else None
    if c_id:
        try:
            c_id = uuid.UUID(str(c_id))
        except Exception:
            pass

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
    import uuid
    try:
        target_id = uuid.UUID(str(id))
    except Exception:
        target_id = id

    ct = db.query(Contato).filter(Contato.id == target_id).first()
    if not ct:
        raise HTTPException(status_code=404, detail="Contato não encontrado")

    db.delete(ct)
    db.commit()
    return {"status": "success", "message": "Contato excluído com sucesso"}


@router.get("/clientes-lista")
def listar_clientes_simplificados(db: Session = Depends(get_db)):
    """
    Retorna a lista simplificada de todas as empresas clientes ativas para dropdowns de vinculação.
    """
    clientes_todos = db.query(Cliente).filter(Cliente.status == "ATIVO").order_by(Cliente.cliente.asc()).all()
    lista = [{"id": str(cl.id), "nome": cl.cliente, "cnpj": cl.cnpj or ""} for cl in clientes_todos]
    return {"status": "success", "clientes_disponiveis": lista}


@router.get("/cliente-info")
async def obter_raio_x_cliente(phone: Optional[str] = None, db: Session = Depends(get_db)):
    """
    Busca no banco PostgreSQL a resolução de contato/cliente pelo telefone.
    """
    clientes_todos = db.query(Cliente).filter(Cliente.status == "ATIVO").order_by(Cliente.cliente.asc()).all()
    lista_clientes_simplificada = [
        {"id": str(cl.id), "nome": cl.cliente, "cnpj": cl.cnpj or ""} for cl in clientes_todos
    ]

    if not phone or phone == "test_list":
        return {
            "status": "not_found",
            "message": "Lista de clientes disponibilizada",
            "clientes_disponiveis": lista_clientes_simplificada
        }

    digits_phone = re.sub(r'[^0-9]', '', phone)
    if not digits_phone:
        return {
            "status": "not_found",
            "message": "Telefone inválido",
            "clientes_disponiveis": lista_clientes_simplificada
        }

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
            "cliente": cliente_payload,
            "clientes_disponiveis": lista_clientes_simplificada
        }

    target_cliente = None
    for c in clientes_todos:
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
            },
            "clientes_disponiveis": lista_clientes_simplificada
        }

    return {
        "status": "not_found",
        "message": "Telefone não localizado na base de contatos",
        "phone": phone,
        "clientes_disponiveis": lista_clientes_simplificada
    }


@router.post("/contatos/importar-chatwoot")
async def importar_contatos_chatwoot(request: Request, db: Session = Depends(get_db)):
    """
    Importa/Sincroniza todos os contatos existentes do Chatwoot para a base PostgreSQL.
    """
    user = _obter_usuario_atual(request, db)
    contas = _obter_contas_permitidas_usuario(user, db)

    total_processados = 0
    criados = 0
    atualizados = 0
    tenant_id = user.tenant_id if user else None

    contatos_db = db.query(Contato).all()
    mapa_contatos = {}

    def _obter_chave_tel(tel: str) -> Optional[str]:
        if not tel:
            return None
        d = re.sub(r'[^0-9]', '', str(tel))
        if len(d) >= 8:
            return d[-8:]
        return d if d else None

    for ct in contatos_db:
        key = _obter_chave_tel(ct.telefone)
        if key:
            mapa_contatos[key] = ct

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
    else:
        target_account = contas[area_key]

    target_inbox = settings.CHATWOOT_AREA_INBOXES.get(area_key) or settings.CHATWOOT_INBOX_ID

    nome_target = data.nome or "Cliente/Contato"
    phone_target = data.telefone
    email_target = None

    if data.contato_id:
        ct = db.query(Contato).filter(Contato.id == data.contato_id).first()
        if ct:
            nome_target = ct.nome
            phone_target = ct.telefone
            email_target = ct.email

    if not phone_target:
        raise HTTPException(status_code=400, detail="É necessário informar um número de telefone ou selecionar um contato válido.")

    if not data.template_name:
        raise HTTPException(status_code=400, detail="A mensagem inicial deve ser obrigatoriamente um template aprovado do WhatsApp.")

    contact_id = await chatwoot_service.get_or_create_contact(
        name=nome_target,
        email=email_target or f"contato_{re.sub(r'[^0-9]', '', phone_target)}@janiopontes.com.br",
        phone_number=phone_target,
        account_id=target_account,
        inbox_id=target_inbox
    )
    if not contact_id:
        raise HTTPException(status_code=500, detail="Falha ao sincronizar/criar contato na conta de atendimento.")

    conversation_id = await chatwoot_service.get_or_create_conversation(
        contact_id=contact_id,
        account_id=target_account,
        inbox_id=target_inbox
    )
    if not conversation_id:
        raise HTTPException(status_code=500, detail="Falha ao abrir nova conversa no canal de atendimento.")

    # Atribuir conversa ao atendente (ou agente padrão) e marcar etiquetas para desativar o bot do Typebot
    await chatwoot_service.assign_to_default_agent(conversation_id, agent_email=user.email if user else None, account_id=target_account)
    await chatwoot_service.add_conversation_labels(conversation_id, ["sistema", "proativo"], account_id=target_account)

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

    params_envio = data.template_params or []
    if not params_envio or not any(str(p).strip() for p in params_envio):
        params_envio = [nome_target]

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
