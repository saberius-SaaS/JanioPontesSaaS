"""
Router Web / API para a Central de Comunicação Interna e Alinhamentos.
Suporta threads, upload de anexos no GCS, carimbo de ciência e controle de visibilidade RBAC.
"""
from typing import Optional, List
from uuid import UUID
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Form, Query, UploadFile, File, status
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, and_, desc

from app.core.timezone import agora_br
from app import models
from app.database import get_db
from app.api.deps import require_login
from app.schemas.comunicacao_interna import ComunicacaoCreate
from app.services.comunicacao_service import (
    criar_comunicacao,
    registrar_resposta,
    marcar_como_lido,
    registrar_ciencia,
    adicionar_participantes,
    remover_participante,
    alterar_status_comunicacao,
    contar_pendencias_usuario,
    usuario_tem_acesso_comunicacao
)
from app.models.comunicacao_interna import (
    PrioridadeComunicacao,
    StatusComunicacao,
    PapelParticipante,
    ComunicacaoInterna,
    ComunicacaoParticipante,
    ComunicacaoMensagem
)
from app.core.storage_service import storage_service

from app.core.timezone import agora_br, formatar_brasilia

logger = logging.getLogger(__name__)

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia

DEPARTAMENTOS_PADRAO = ["PESSOAL", "FISCAL", "CONTABIL", "SOCIETARIO", "DIRETORIA", "GERAL"]


@router.get("/comunicacoes", response_class=HTMLResponse)
async def listar_comunicacoes_page(
    request: Request,
    filtro: Optional[str] = Query("todas"),  # "todas", "pendentes", "minhas", "copia"
    status_filter: Optional[str] = Query(None),
    departamento_filter: Optional[str] = Query(None),
    cliente_id: Optional[str] = Query(None),
    busca: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Página principal com lista de tópicos e filtros ágeis."""
    tenant_id = current_user.tenant_id
    eh_admin = current_user.nivel in ["ADMIN", "MASTER"]

    query = (
        db.query(ComunicacaoInterna)
        .options(
            joinedload(ComunicacaoInterna.cliente),
            joinedload(ComunicacaoInterna.criado_por),
            joinedload(ComunicacaoInterna.participantes).joinedload(ComunicacaoParticipante.usuario),
            joinedload(ComunicacaoInterna.mensagens)
        )
        .filter(ComunicacaoInterna.tenant_id == tenant_id)
    )

    # 1. Filtro de Segurança / RBAC
    if not eh_admin:
        # Usuário comum só vê onde é criador OU participante
        subq_parts = (
            db.query(ComunicacaoParticipante.comunicacao_id)
            .filter(
                ComunicacaoParticipante.tenant_id == tenant_id,
                ComunicacaoParticipante.usuario_id == current_user.id
            )
            .subquery()
        )
        query = query.filter(
            or_(
                ComunicacaoInterna.criado_por_id == current_user.id,
                ComunicacaoInterna.id.in_(subq_parts)
            )
        )

    # 2. Filtros de Navegação Rápida
    if filtro == "pendentes":
        # Pendente de leitura ou ciência para o usuário logado
        subq_pendentes = (
            db.query(ComunicacaoParticipante.comunicacao_id)
            .filter(
                ComunicacaoParticipante.tenant_id == tenant_id,
                ComunicacaoParticipante.usuario_id == current_user.id,
                or_(
                    ComunicacaoParticipante.lido == False,
                    ComunicacaoParticipante.ciente == False
                )
            )
            .subquery()
        )
        query = query.filter(
            ComunicacaoInterna.status == StatusComunicacao.ABERTO,
            ComunicacaoInterna.id.in_(subq_pendentes)
        )
    elif filtro == "minhas":
        # Criadas por mim
        query = query.filter(ComunicacaoInterna.criado_por_id == current_user.id)
    elif filtro == "copia":
        # Onde estou em cópia de ciência
        subq_copias = (
            db.query(ComunicacaoParticipante.comunicacao_id)
            .filter(
                ComunicacaoParticipante.tenant_id == tenant_id,
                ComunicacaoParticipante.usuario_id == current_user.id,
                ComunicacaoParticipante.papel == PapelParticipante.COPIA_CIENCIA
            )
            .subquery()
        )
        query = query.filter(ComunicacaoInterna.id.in_(subq_copias))

    # 3. Filtros Específicos
    if status_filter:
        query = query.filter(ComunicacaoInterna.status == status_filter)
    if departamento_filter:
        query = query.filter(ComunicacaoInterna.departamento_origem == departamento_filter)
    if cliente_id:
        try:
            c_uuid = UUID(cliente_id)
            query = query.filter(ComunicacaoInterna.cliente_id == c_uuid)
        except ValueError:
            pass

    if busca:
        termo = f"%{busca.strip()}%"
        query = query.filter(
            or_(
                ComunicacaoInterna.codigo.ilike(termo),
                ComunicacaoInterna.titulo.ilike(termo)
            )
        )

    todas_comunicacoes = query.order_by(desc(ComunicacaoInterna.atualizado_em)).all()

    # Prepara lista de clientes e usuários ativos para o modal de criação
    clientes = (
        db.query(models.Cliente)
        .filter(models.Cliente.tenant_id == tenant_id)
        .order_by(models.Cliente.cliente)
        .all()
    )
    usuarios = (
        db.query(models.Usuario)
        .filter(models.Usuario.tenant_id == tenant_id, models.Usuario.ativo == True)
        .order_by(models.Usuario.nome)
        .all()
    )

    # Contagem de pendências do usuário para o badge / alerta
    pendencias_count = contar_pendencias_usuario(db, tenant_id, current_user.id)

    return templates.TemplateResponse(
        request=request,
        name="comunicacoes/index.html",
        context={
            "user": current_user,
            "comunicacoes": todas_comunicacoes,
            "clientes": clientes,
            "usuarios": usuarios,
            "departamentos": DEPARTAMENTOS_PADRAO,
            "filtro": filtro or "todas",
            "status_filter": status_filter or "",
            "departamento_filter": departamento_filter or "",
            "cliente_id": cliente_id or "",
            "busca": busca or "",
            "pendencias_count": pendencias_count,
            "agora_br": agora_br
        }
    )


@router.post("/comunicacoes", response_class=JSONResponse)
async def criar_comunicacao_endpoint(
    request: Request,
    titulo: str = Form(...),
    conteudo: str = Form(...),
    departamento_origem: str = Form(...),
    prioridade: str = Form("NORMAL"),
    cliente_id: Optional[str] = Form(None),
    destinatarios_ids: List[str] = Form(...),
    copias_ids: Optional[List[str]] = Form(None),
    arquivos: Optional[List[UploadFile]] = File(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Cria uma nova thread de comunicação com suporte a múltiplos destinatários e anexos."""
    tenant_id = current_user.tenant_id

    # Normalizar IDs
    c_uuid = UUID(cliente_id) if cliente_id and cliente_id.strip() else None
    
    # Destinatários podem vir como lista ou string separada por vírgula
    d_uuids = []
    for d in destinatarios_ids:
        if d:
            for item in d.split(","):
                item_clean = item.strip()
                if item_clean:
                    try:
                        d_uuids.append(UUID(item_clean))
                    except ValueError:
                        pass

    cp_uuids = []
    if copias_ids:
        for cp in copias_ids:
            if cp:
                for item in cp.split(","):
                    item_clean = item.strip()
                    if item_clean:
                        try:
                            cp_uuids.append(UUID(item_clean))
                        except ValueError:
                            pass

    if not d_uuids:
        raise HTTPException(status_code=400, detail="Selecione ao menos um destinatário principal.")

    # Processar upload de arquivos para o GCS
    anexos_metadados = []
    nome_pasta_cliente = "Geral"
    if c_uuid:
        cliente_obj = db.query(models.Cliente).filter(models.Cliente.id == c_uuid).first()
        if cliente_obj:
            nome_pasta_cliente = cliente_obj.cliente

    if arquivos:
        for arq in arquivos:
            if arq and arq.filename and arq.filename.strip():
                try:
                    url_anexo = await storage_service.upload_file(arq, cliente_nome=f"Comunicacoes_{nome_pasta_cliente}")
                    anexos_metadados.append({
                        "nome": arq.filename,
                        "url": url_anexo,
                        "tamanho": arq.size if hasattr(arq, "size") else 0,
                        "tipo": arq.content_type
                    })
                except Exception as e:
                    logger.error(f"[COMUNICACAO] Erro ao fazer upload de anexo {arq.filename}: {e}")

    dados = ComunicacaoCreate(
        titulo=titulo,
        conteudo=conteudo,
        cliente_id=c_uuid,
        departamento_origem=departamento_origem,
        prioridade=PrioridadeComunicacao(prioridade),
        destinatarios_ids=d_uuids,
        copias_ids=cp_uuids
    )

    comunicacao = criar_comunicacao(
        db=db,
        tenant_id=tenant_id,
        usuario_atual=current_user,
        dados=dados,
        anexos_iniciais=anexos_metadados
    )

    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content={
            "success": True,
            "message": "Comunicação iniciada com sucesso!",
            "id": str(comunicacao.id),
            "codigo": comunicacao.codigo
        }
    )


@router.get("/comunicacoes/{comunicacao_id}", response_class=HTMLResponse)
async def detalhe_comunicacao_page(
    request: Request,
    comunicacao_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Página detalhada da thread de comunicação."""
    tenant_id = current_user.tenant_id

    comunicacao = (
        db.query(ComunicacaoInterna)
        .options(
            joinedload(ComunicacaoInterna.cliente),
            joinedload(ComunicacaoInterna.criado_por),
            joinedload(ComunicacaoInterna.participantes).joinedload(ComunicacaoParticipante.usuario),
            joinedload(ComunicacaoInterna.mensagens).joinedload(ComunicacaoMensagem.usuario)
        )
        .filter(ComunicacaoInterna.id == comunicacao_id, ComunicacaoInterna.tenant_id == tenant_id)
        .first()
    )

    if not comunicacao:
        raise HTTPException(status_code=404, detail="Comunicação não encontrada.")

    # Validar autorização
    if not usuario_tem_acesso_comunicacao(comunicacao, current_user):
        raise HTTPException(status_code=403, detail="Você não tem permissão para acessar esta comunicação.")

    # Registrar leitura automaticamente para o usuário atual
    marcar_como_lido(db, tenant_id, comunicacao.id, current_user.id)

    # Identificar status do participante logado
    meu_registro = next((p for p in comunicacao.participantes if p.usuario_id == current_user.id), None)
    
    # Pode concluir/reabrir: criador ou ADMIN/MASTER
    pode_gerenciar = (current_user.nivel in ["ADMIN", "MASTER"]) or (comunicacao.criado_por_id == current_user.id)

    # Usuários disponíveis para adicionar novos participantes
    usuarios_existentes_ids = {p.usuario_id for p in comunicacao.participantes}
    usuarios_disponiveis = (
        db.query(models.Usuario)
        .filter(
            models.Usuario.tenant_id == tenant_id,
            models.Usuario.ativo == True,
            ~models.Usuario.id.in_(usuarios_existentes_ids)
        )
        .order_by(models.Usuario.nome)
        .all()
    )

    return templates.TemplateResponse(
        request=request,
        name="comunicacoes/detalhe.html",
        context={
            "user": current_user,
            "comunicacao": comunicacao,
            "meu_registro": meu_registro,
            "pode_gerenciar": pode_gerenciar,
            "usuarios_disponiveis": usuarios_disponiveis,
            "agora_br": agora_br
        }
    )


@router.post("/comunicacoes/{comunicacao_id}/responder", response_class=JSONResponse)
async def responder_comunicacao_endpoint(
    request: Request,
    comunicacao_id: UUID,
    conteudo: str = Form(...),
    arquivos: Optional[List[UploadFile]] = File(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Adiciona uma réplica na thread da comunicação."""
    tenant_id = current_user.tenant_id

    # Busca a comunicação para saber a pasta segura
    comunicacao = (
        db.query(ComunicacaoInterna)
        .options(joinedload(ComunicacaoInterna.cliente))
        .filter(ComunicacaoInterna.id == comunicacao_id, ComunicacaoInterna.tenant_id == tenant_id)
        .first()
    )
    if not comunicacao:
        raise HTTPException(status_code=404, detail="Comunicação não encontrada.")

    nome_pasta_cliente = comunicacao.cliente.cliente if comunicacao.cliente else "Geral"

    anexos_metadados = []
    if arquivos:
        for arq in arquivos:
            if arq and arq.filename and arq.filename.strip():
                try:
                    url_anexo = await storage_service.upload_file(arq, cliente_nome=f"Comunicacoes_{nome_pasta_cliente}")
                    anexos_metadados.append({
                        "nome": arq.filename,
                        "url": url_anexo,
                        "tamanho": arq.size if hasattr(arq, "size") else 0,
                        "tipo": arq.content_type
                    })
                except Exception as e:
                    logger.error(f"[COMUNICACAO] Erro ao anexar arquivo na resposta: {e}")

    nova_msg = registrar_resposta(
        db=db,
        tenant_id=tenant_id,
        comunicacao_id=comunicacao_id,
        usuario_atual=current_user,
        conteudo=conteudo,
        anexos=anexos_metadados
    )

    return JSONResponse(
        content={
            "success": True,
            "message": "Resposta enviada com sucesso!",
            "id": str(nova_msg.id)
        }
    )


@router.post("/comunicacoes/{comunicacao_id}/ciente", response_class=JSONResponse)
async def registrar_ciencia_endpoint(
    request: Request,
    comunicacao_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Registra formalmente a ciência do usuário logado na comunicação."""
    tenant_id = current_user.tenant_id
    sucesso = registrar_ciencia(db, tenant_id, comunicacao_id, current_user.id)

    if not sucesso:
        raise HTTPException(status_code=400, detail="Você não está cadastrado como participante desta comunicação.")

    return JSONResponse(
        content={"success": True, "message": "Ciência confirmada e carimbada com sucesso!"}
    )


@router.post("/comunicacoes/{comunicacao_id}/status", response_class=JSONResponse)
async def alterar_status_endpoint(
    request: Request,
    comunicacao_id: UUID,
    novo_status: str = Form(...),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Altera o status da comunicação (ex: CONCLUIDO ou ABERTO)."""
    tenant_id = current_user.tenant_id
    comunicacao = alterar_status_comunicacao(
        db=db,
        tenant_id=tenant_id,
        comunicacao_id=comunicacao_id,
        novo_status=StatusComunicacao(novo_status),
        usuario_atual=current_user
    )

    return JSONResponse(
        content={"success": True, "message": f"Status atualizado para {comunicacao.status.value}."}
    )


@router.post("/comunicacoes/{comunicacao_id}/adicionar-participante", response_class=JSONResponse)
async def adicionar_participante_endpoint(
    request: Request,
    comunicacao_id: UUID,
    usuario_id: str = Form(...),
    papel: str = Form("COPIA_CIENCIA"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Adiciona um novo participante à thread existente."""
    tenant_id = current_user.tenant_id
    u_uuid = UUID(usuario_id)

    novos = adicionar_participantes(
        db=db,
        tenant_id=tenant_id,
        comunicacao_id=comunicacao_id,
        novos_participantes=[{"usuario_id": u_uuid, "papel": PapelParticipante(papel)}],
        usuario_atual=current_user
    )

    return JSONResponse(
        content={
            "success": True,
            "message": "Participante adicionado à conversa com sucesso!",
            "inseridos": len(novos)
        }
    )


@router.post("/comunicacoes/{comunicacao_id}/remover-participante", response_class=JSONResponse)
async def remover_participante_endpoint(
    request: Request,
    comunicacao_id: UUID,
    usuario_id: str = Form(...),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Remove um participante indevido da thread de comunicação."""
    tenant_id = current_user.tenant_id
    try:
        u_uuid = UUID(usuario_id.strip())
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="ID de usuário inválido.")

    remover_participante(
        db=db,
        tenant_id=tenant_id,
        comunicacao_id=comunicacao_id,
        usuario_id_para_remover=u_uuid,
        usuario_atual=current_user
    )

    return JSONResponse(
        content={
            "success": True,
            "message": "Participante removido da comunicação com sucesso!"
        }
    )


@router.get("/api/comunicacoes/pendencias-count", response_class=JSONResponse)
async def obter_pendencias_count_endpoint(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """API rápida para polling/badge no frontend sobre comunicações pendentes."""
    count = contar_pendencias_usuario(db, current_user.tenant_id, current_user.id)
    return JSONResponse(content={"pendencias": count})
