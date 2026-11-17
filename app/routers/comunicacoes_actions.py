"""
Endpoints de Ação e API para a Central de Comunicações Internas.
Gerencia criação, respostas (threads), confirmação de ciência, alteração de status e participantes.
"""
from typing import Optional, List
from uuid import UUID
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Form, UploadFile, File, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, joinedload

from app import models
from app.database import get_db
from app.api.deps import require_login
from app.schemas.comunicacao_interna import ComunicacaoCreate
from app.services.comunicacao_service import (
    criar_comunicacao,
    registrar_resposta,
    registrar_ciencia,
    adicionar_participantes,
    remover_participante,
    alterar_status_comunicacao,
    contar_pendencias_usuario,
)
from app.models.comunicacao_interna import (
    PrioridadeComunicacao,
    StatusComunicacao,
    PapelParticipante,
    ComunicacaoInterna,
)
from app.core.storage_service import storage_service

logger = logging.getLogger(__name__)
router = APIRouter()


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
