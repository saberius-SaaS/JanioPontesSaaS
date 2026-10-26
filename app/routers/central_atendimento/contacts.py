from fastapi import APIRouter, Depends, HTTPException, Request, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from typing import Optional
import logging
import re

from app.database import get_db
from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service
from app.models.cliente import Cliente
from app.models.contato import Contato
from app.services.central_atendimento.outbound_service import outbound_service
from app.services.central_atendimento.broadcast_service import broadcast_service
from .schemas import ContatoSchema, IniciarConversaSchema, DisparoMultiploRequest
from .helpers import _obter_usuario_atual, _obter_contas_permitidas_usuario
from .conversations import invalidar_cache_telefones_central, _CONVERSAS_CACHE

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
    user = _obter_usuario_atual(request, db)
    q = db.query(Contato)
    if tipo and tipo != "TODOS":
        q = q.filter(Contato.tipo == tipo)
    if cliente_id:
        q = q.filter(Contato.cliente_id == cliente_id)
    if query:
        term = f"%{query.strip()}%"
        q = q.filter((Contato.nome.ilike(term)) | (Contato.telefone.ilike(term)) | (Contato.email.ilike(term)))

    contatos = q.order_by(Contato.nome.asc()).all()
    clientes = db.query(Cliente).filter(
        or_(Cliente.status.is_(None), func.upper(Cliente.status) != "INATIVO")
    ).all()
    mapa_clientes = {
        str(c.id): (f"{c.cliente} ({c.nome_fantasia})" if c.nome_fantasia and c.nome_fantasia != c.cliente else c.cliente)
        for c in clientes
    }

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
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Cadastra um novo contato (vinculado a um cliente ou avulso) e sincroniza com o Chatwoot.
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

    # Identificar nome da empresa vinculada para padronização
    nome_empresa = None
    if novo_contato.cliente_id:
        cli = db.query(Cliente).filter(Cliente.id == novo_contato.cliente_id).first()
        if cli:
            nome_empresa = (cli.nome_fantasia.strip() if cli.nome_fantasia else None) or (cli.cliente.strip() if cli.cliente else None)
    nome_chatwoot = f"{novo_contato.nome.strip()} ({nome_empresa})" if nome_empresa else novo_contato.nome.strip()

    # Sincronizar em background com todas as contas do Chatwoot
    background_tasks.add_task(
        chatwoot_service.atualizar_contato_em_todas_as_contas,
        phone_number=novo_contato.telefone,
        new_name=nome_chatwoot,
        email=novo_contato.email
    )

    invalidar_cache_telefones_central()
    _CONVERSAS_CACHE.clear()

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
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Atualiza dados de um contato existente e sincroniza com o Chatwoot.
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

    # Identificar nome da empresa vinculada para padronização
    nome_empresa = None
    if ct.cliente_id:
        cli = db.query(Cliente).filter(Cliente.id == ct.cliente_id).first()
        if cli:
            nome_empresa = (cli.nome_fantasia.strip() if cli.nome_fantasia else None) or (cli.cliente.strip() if cli.cliente else None)
    nome_chatwoot = f"{ct.nome.strip()} ({nome_empresa})" if nome_empresa else ct.nome.strip()

    # Sincronizar em background com todas as contas do Chatwoot
    background_tasks.add_task(
        chatwoot_service.atualizar_contato_em_todas_as_contas,
        phone_number=ct.telefone,
        new_name=nome_chatwoot,
        email=ct.email
    )

    invalidar_cache_telefones_central()
    _CONVERSAS_CACHE.clear()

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
    invalidar_cache_telefones_central()
    _CONVERSAS_CACHE.clear()
    return {"status": "success", "message": "Contato excluído com sucesso"}


@router.get("/clientes-lista")
def listar_clientes_simplificados(request: Request, db: Session = Depends(get_db)):
    """
    Retorna a lista simplificada de todas as empresas clientes ativas para dropdowns de vinculação.
    """
    user = _obter_usuario_atual(request, db)
    q = db.query(Cliente).filter(
        or_(
            Cliente.status.is_(None),
            func.upper(Cliente.status) == "ATIVO",
            func.upper(Cliente.status) != "INATIVO"
        )
    )
    if user and user.tenant_id:
        q = q.filter(Cliente.tenant_id == user.tenant_id)

    clientes_todos = q.order_by(func.coalesce(Cliente.cliente, Cliente.nome_fantasia).asc()).all()
    lista = []
    for cl in clientes_todos:
        razao = (cl.cliente or "").strip()
        fantasia = (cl.nome_fantasia or "").strip()
        if fantasia and fantasia.lower() != razao.lower():
            nome_exibicao = f"{razao} ({fantasia})"
        else:
            nome_exibicao = razao or fantasia or "Empresa sem nome"

        lista.append({
            "id": str(cl.id),
            "nome": nome_exibicao,
            "razao_social": razao,
            "nome_fantasia": fantasia,
            "cnpj": cl.cnpj or ""
        })
    return {"status": "success", "clientes_disponiveis": lista}


@router.get("/cliente-info")
async def obter_raio_x_cliente(request: Request, phone: Optional[str] = None, db: Session = Depends(get_db)):
    """
    Busca no banco PostgreSQL a resolução de contato/cliente pelo telefone.
    """
    user = _obter_usuario_atual(request, db)
    q = db.query(Cliente).filter(
        or_(
            Cliente.status.is_(None),
            func.upper(Cliente.status) == "ATIVO",
            func.upper(Cliente.status) != "INATIVO"
        )
    )
    if user and user.tenant_id:
        q = q.filter(Cliente.tenant_id == user.tenant_id)

    clientes_todos = q.order_by(func.coalesce(Cliente.cliente, Cliente.nome_fantasia).asc()).all()
    lista_clientes_simplificada = [
        {
            "id": str(cl.id),
            "nome": f"{cl.cliente} ({cl.nome_fantasia})" if cl.nome_fantasia and cl.nome_fantasia != cl.cliente else cl.cliente,
            "cnpj": cl.cnpj or ""
        }
        for cl in clientes_todos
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
    return await outbound_service.iniciar_conversa_outbound(data=data, user=user, db=db)


@router.post("/disparo-multiplo")
async def executar_disparo_multiplo(data: DisparoMultiploRequest, request: Request, db: Session = Depends(get_db)):
    """
    Executa o Disparo Múltiplo de mensagens ativas (Outbound) via Templates Meta WhatsApp para a lista de contatos.
    """
    user = _obter_usuario_atual(request, db)
    return await broadcast_service.executar_disparo_multiplo(data=data, user=user, db=db)


@router.get("/janela-status")
async def consultar_status_janela(
    request: Request,
    telefone: Optional[str] = None,
    contato_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Verifica em tempo real se o contato/telefone possui Janela de 24h Meta ativa
    e qual foi o último departamento/conversa envolvido.
    """
    user = _obter_usuario_atual(request, db)
    nome_target = None
    phone_target = telefone

    if contato_id:
        ct = db.query(Contato).filter(Contato.id == contato_id).first()
        if ct:
            nome_target = ct.nome
            phone_target = ct.telefone

    if not phone_target:
        raise HTTPException(status_code=400, detail="É necessário informar o telefone ou contato_id.")

    import time
    import asyncio
    now_ts = int(time.time())

    contas_map = dict(settings.CHATWOOT_AREA_ACCOUNTS)
    dept_accounts = [(k, v) for k, v in contas_map.items()]
    if settings.CHATWOOT_ACCOUNT_ID not in [acc for _, acc in dept_accounts]:
        dept_accounts.append(("PRINCIPAL", settings.CHATWOOT_ACCOUNT_ID))

    async def _check_acc(area_k: str, acc_id: int):
        try:
            latest = await chatwoot_service.find_latest_conversation_by_phone(
                phone_number=phone_target,
                account_id=acc_id,
                max_age_seconds=86400
            )
            if latest:
                return {
                    "area_key": area_k,
                    "account_id": acc_id,
                    "conversation_id": latest.get("id"),
                    "status": latest.get("status"),
                    "activity_time": latest.get("activity_time", 0),
                    "is_open": latest.get("is_open", False),
                    "is_recent": latest.get("is_recent", False),
                    "can_reply": latest.get("can_reply", True)
                }
        except Exception as e:
            logger.warning(f"[JANELA STATUS] Falha ao consultar {area_k} (#{acc_id}): {e}")
        return None

    results = await asyncio.gather(*[_check_acc(k, v) for k, v in dept_accounts], return_exceptions=True)
    valid_candidates = [r for r in results if isinstance(r, dict) and r.get("conversation_id")]

    if not valid_candidates:
        return {
            "status": "success",
            "phone": phone_target,
            "name": nome_target,
            "janela_aberta": False,
            "horas_restantes": 0.0,
            "ultima_conversa": None
        }

    # Priorizar conversa aberta se houver; senão pela mais recente
    open_candidates = [c for c in valid_candidates if c.get("is_open")]
    if open_candidates:
        open_candidates.sort(key=lambda x: x["activity_time"], reverse=True)
        top = open_candidates[0]
    else:
        valid_candidates.sort(key=lambda x: x["activity_time"], reverse=True)
        top = valid_candidates[0]

    act_time = top.get("activity_time") or 0
    age_seconds = (now_ts - act_time) if act_time > 0 else 999999
    is_within_24h = (0 <= age_seconds <= 86400)
    can_reply = bool(top.get("can_reply", True))

    janela_aberta = is_within_24h and can_reply
    horas_restantes = max(0.0, round((86400 - age_seconds) / 3600.0, 1)) if is_within_24h else 0.0

    from .helpers import MAPA_NOMES_AREAS
    area_nome = MAPA_NOMES_AREAS.get(top["area_key"], "Central Geral" if top["area_key"] == "PRINCIPAL" else top["area_key"].capitalize())

    return {
        "status": "success",
        "phone": phone_target,
        "name": nome_target,
        "janela_aberta": janela_aberta,
        "horas_restantes": horas_restantes,
        "ultima_conversa": {
            "id": top["conversation_id"],
            "account_id": top["account_id"],
            "area_key": top["area_key"],
            "area_nome": area_nome,
            "status": top["status"],
            "can_reply": top["can_reply"]
        }
    }

