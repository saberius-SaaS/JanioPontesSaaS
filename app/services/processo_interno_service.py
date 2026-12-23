"""
Serviço de Negócio para Processos Internos.
Regras de permissão, tramitação, geração de código e registro de atuações.
"""
from datetime import datetime
from typing import Optional
from uuid import UUID
from app.core.timezone import agora_br

from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import desc

import asyncio
import logging

from app.models.processo_interno import ProcessoInterno, ProcessoAtuacao, StatusProcesso, PrioridadeProcesso, VisibilidadeProcesso
from app.models.usuario import Usuario
from app.schemas.processo_interno import ProcessoInternoCreate, ProcessoAtuacaoCreate
from app.core.email_service import email_service

logger = logging.getLogger(__name__)


def _disparar_email_notificacao_processo(
    db: Session,
    processo: ProcessoInterno,
    responsavel_id: UUID,
    remetente: Usuario,
    tipo_evento: str,  # "novo" ou "tramite"
    descricao_evento: str
):
    """Auxiliar para disparar o e-mail de notificação de forma segura sem travar a requisição."""
    if not responsavel_id:
        return

    responsavel = db.query(Usuario).filter(Usuario.id == responsavel_id).first()
    if not responsavel or not responsavel.email:
        return

    prazo_etapa_str = processo.prazo_etapa.strftime("%d/%m/%Y %H:%M") if processo.prazo_etapa else None
    data_limite_str = processo.data_limite.strftime("%d/%m/%Y %H:%M") if processo.data_limite else None

    try:
        # Tenta pegar a execução de um event loop existente ou cria uma tarefa async
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(
                    email_service.enviar_notificacao_processo_interno(
                        para_email=responsavel.email,
                        para_nome=responsavel.nome,
                        remetente_nome=remetente.nome,
                        codigo_processo=processo.codigo,
                        titulo_processo=processo.titulo,
                        area=processo.area_atual,
                        descricao=descricao_evento,
                        tipo_evento=tipo_evento,
                        prazo_etapa=prazo_etapa_str,
                        data_limite=data_limite_str
                    )
                )
            else:
                loop.run_until_complete(
                    email_service.enviar_notificacao_processo_interno(
                        para_email=responsavel.email,
                        para_nome=responsavel.nome,
                        remetente_nome=remetente.nome,
                        codigo_processo=processo.codigo,
                        titulo_processo=processo.titulo,
                        area=processo.area_atual,
                        descricao=descricao_evento,
                        tipo_evento=tipo_evento,
                        prazo_etapa=prazo_etapa_str,
                        data_limite=data_limite_str
                    )
                )
        except RuntimeError:
            asyncio.run(
                email_service.enviar_notificacao_processo_interno(
                    para_email=responsavel.email,
                    para_nome=responsavel.nome,
                    remetente_nome=remetente.nome,
                    codigo_processo=processo.codigo,
                    titulo_processo=processo.titulo,
                    area=processo.area_atual,
                    descricao=descricao_evento,
                    tipo_evento=tipo_evento,
                    prazo_etapa=prazo_etapa_str,
                    data_limite=data_limite_str
                )
            )
    except Exception as e:
        logger.error(f"Erro ao disparar e-mail de notificação do processo {processo.codigo}: {e}")


def gerar_codigo_processo(db: Session, tenant_id: UUID) -> str:
    """Gera um código sequencial amigável no formato PROC-YYYY-XXXX para o tenant."""
    ano_atual = agora_br().year
    prefixo = f"PROC-{ano_atual}-"
    
    ultimo = (
        db.query(ProcessoInterno)
        .filter(ProcessoInterno.codigo.like(f"{prefixo}%"))
        .order_by(desc(ProcessoInterno.codigo))
        .first()
    )
    
    if not ultimo:
        sequencia = 1
    else:
        try:
            num_str = ultimo.codigo.split("-")[-1]
            sequencia = int(num_str) + 1
        except Exception:
            sequencia = 1
            
    return f"{prefixo}{sequencia:04d}"


def criar_processo_interno(
    db: Session,
    tenant_id: UUID,
    usuario_atual: Usuario,
    dados: ProcessoInternoCreate
) -> ProcessoInterno:
    """Cria um novo Processo Interno e registra a atuação inicial de abertura."""
    codigo = gerar_codigo_processo(db, tenant_id)

    processo = ProcessoInterno(
        tenant_id=tenant_id,
        codigo=codigo,
        titulo=dados.titulo,
        descricao=dados.descricao,
        cliente_id=dados.cliente_id,
        area_atual=dados.area_atual,
        responsavel_atual_id=dados.responsavel_atual_id,
        criado_por_id=usuario_atual.id,
        prioridade=dados.prioridade,
        visibilidade=dados.visibilidade,
        status=StatusProcesso.ABERTO,
        data_limite=dados.data_limite,
        prazo_etapa=dados.prazo_etapa
    )

    db.add(processo)
    db.flush()  # Obtém o ID do processo

    # Registro automático da 1ª Atuação (Abertura)
    atuacao_inicial = ProcessoAtuacao(
        tenant_id=tenant_id,
        processo_id=processo.id,
        usuario_id=usuario_atual.id,
        area_origem="SOLICITANTE",
        area_destino=dados.area_atual,
        responsavel_anterior_id=None,
        responsavel_destino_id=dados.responsavel_atual_id,
        descricao=f"Processo criado com o assunto: {dados.titulo}",
        status_anterior=None,
        status_novo=StatusProcesso.ABERTO
    )
    db.add(atuacao_inicial)
    db.commit()
    db.refresh(processo)

    # Dispara e-mail para o responsável atribuído na abertura
    if dados.responsavel_atual_id:
        _disparar_email_notificacao_processo(
            db=db,
            processo=processo,
            responsavel_id=dados.responsavel_atual_id,
            remetente=usuario_atual,
            tipo_evento="novo",
            descricao_evento=dados.descricao
        )

    return processo


def registrar_atuacao(
    db: Session,
    tenant_id: UUID,
    usuario_atual: Usuario,
    processo_id: UUID,
    dados: ProcessoAtuacaoCreate
) -> ProcessoAtuacao:
    """
    Registra uma nova atuação no processo, atualizando responsável, área e status.
    Valida as regras de permissão para finalização (CONCLUIDO/CANCELADO).
    """
    processo = (
        db.query(ProcessoInterno)
        .filter(ProcessoInterno.id == processo_id, ProcessoInterno.tenant_id == tenant_id)
        .first()
    )

    if not processo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Processo Interno não encontrado."
        )

    # Regra de Permissão para Conclusão / Cancelamento
    if dados.status_novo in [StatusProcesso.CONCLUIDO, StatusProcesso.CANCELADO]:
        is_criador = (processo.criado_por_id == usuario_atual.id)
        is_responsavel = (processo.responsavel_atual_id == usuario_atual.id)
        is_admin_or_master = usuario_atual.nivel in ["ADMIN", "MASTER"]
        
        if not (is_criador or is_responsavel or is_admin_or_master):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas o criador do processo, o responsável atual ou Administradores/Gestores podem finalizar ou cancelar o processo."
            )

    # Armazena estado anterior para a auditoria
    area_origem = processo.area_atual
    responsavel_anterior_id = processo.responsavel_atual_id
    status_anterior = processo.status

    # Atualiza área e responsável se fornecidos
    area_destino = dados.area_destino or processo.area_atual
    responsavel_destino_id = dados.responsavel_destino_id or processo.responsavel_atual_id

    processo.area_atual = area_destino
    processo.responsavel_atual_id = responsavel_destino_id
    processo.status = dados.status_novo
    
    if dados.prazo_etapa:
        processo.prazo_etapa = dados.prazo_etapa

    atuacao = ProcessoAtuacao(
        tenant_id=tenant_id,
        processo_id=processo.id,
        usuario_id=usuario_atual.id,
        area_origem=area_origem,
        area_destino=area_destino,
        responsavel_anterior_id=responsavel_anterior_id,
        responsavel_destino_id=responsavel_destino_id,
        descricao=dados.descricao,
        anexos_json=dados.anexos_json,
        status_anterior=status_anterior,
        status_novo=dados.status_novo
    )

    db.add(atuacao)
    db.commit()
    db.refresh(processo)
    db.refresh(atuacao)

    # Dispara e-mail de notificação se o processo tiver um responsável de destino
    # e se ele for diferente do usuário logado que tramitou ou se foi alterado
    if responsavel_destino_id and responsavel_destino_id != usuario_atual.id:
        _disparar_email_notificacao_processo(
            db=db,
            processo=processo,
            responsavel_id=responsavel_destino_id,
            remetente=usuario_atual,
            tipo_evento="tramite",
            descricao_evento=dados.descricao
        )

    return atuacao


def usuario_tem_acesso_processo(processo: ProcessoInterno, usuario: Usuario) -> bool:
    """
    Verifica se o usuário tem permissão para visualizar o processo:
    - Se for ABERTO: todos do tenant têm acesso.
    - Se for RESTRITO: apenas ADMIN, MASTER, o Criador do processo ou o Responsável Atual.
    """
    from app.models.processo_interno import VisibilidadeProcesso
    
    if processo.visibilidade == VisibilidadeProcesso.ABERTO:
        return True
        
    if usuario.nivel in ["ADMIN", "MASTER"]:
        return True
        
    if processo.criado_por_id == usuario.id or processo.responsavel_atual_id == usuario.id:
        return True
        
    # Verifica se o usuário atuou no processo em algum momento
    if any(a.usuario_id == usuario.id for a in processo.atuacoes):
        return True

    return False


def editar_processo_interno(
    db: Session,
    tenant_id: UUID,
    usuario_atual: Usuario,
    processo_id: UUID,
    titulo: Optional[str] = None,
    descricao: Optional[str] = None,
    cliente_id: Optional[UUID] = None,
    area_atual: Optional[str] = None,
    responsavel_atual_id: Optional[UUID] = None,
    prioridade: Optional[PrioridadeProcesso] = None,
    visibilidade: Optional[VisibilidadeProcesso] = None,
    data_limite: Optional[datetime] = None,
    prazo_etapa: Optional[datetime] = None
) -> ProcessoInterno:
    """
    Permite ao criador ou administrador/gestor editar as informações do processo interno.
    """
    processo = (
        db.query(ProcessoInterno)
        .filter(ProcessoInterno.id == processo_id, ProcessoInterno.tenant_id == tenant_id)
        .first()
    )

    if not processo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Processo Interno não encontrado."
        )

    is_criador = (processo.criado_por_id == usuario_atual.id)
    is_admin_or_master = usuario_atual.nivel in ["ADMIN", "MASTER"]

    if not (is_criador or is_admin_or_master):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas o criador do processo ou Administradores/Gestores podem editar as informações."
        )

    responsavel_anterior_id = processo.responsavel_atual_id

    if titulo:
        processo.titulo = titulo
    if descricao:
        processo.descricao = descricao
    if cliente_id is not None:
        processo.cliente_id = cliente_id
    if area_atual:
        processo.area_atual = area_atual
    if responsavel_atual_id is not None:
        processo.responsavel_atual_id = responsavel_atual_id
    if prioridade:
        processo.prioridade = prioridade
    if visibilidade:
        processo.visibilidade = visibilidade
    if data_limite is not None:
        processo.data_limite = data_limite
    if prazo_etapa is not None:
        processo.prazo_etapa = prazo_etapa

    db.commit()
    db.refresh(processo)

    # Se o responsável foi alterado e for diferente do usuário logado, notifica por e-mail
    if (
        responsavel_atual_id 
        and responsavel_atual_id != responsavel_anterior_id 
        and responsavel_atual_id != usuario_atual.id
    ):
        _disparar_email_notificacao_processo(
            db=db,
            processo=processo,
            responsavel_id=responsavel_atual_id,
            remetente=usuario_atual,
            tipo_evento="tramite",
            descricao_evento=f"Processo atribuído a você através da edição de dados por {usuario_atual.nome}."
        )

    return processo

