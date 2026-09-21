"""
Serviço de Negócio para Processos Internos.
Regras de permissão, tramitação, geração de código e registro de atuações.
"""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.models.processo_interno import ProcessoInterno, ProcessoAtuacao, StatusProcesso, PrioridadeProcesso, VisibilidadeProcesso
from app.models.usuario import Usuario
from app.schemas.processo_interno import ProcessoInternoCreate, ProcessoAtuacaoCreate


def gerar_codigo_processo(db: Session, tenant_id: UUID) -> str:
    """Gera um código sequencial amigável no formato PROC-YYYY-XXXX para o tenant."""
    ano_atual = datetime.now().year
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
        is_admin_or_master = usuario_atual.nivel in ["ADMIN", "MASTER"]
        
        if not (is_criador or is_admin_or_master):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas o criador do processo ou Administradores/Gestores podem finalizar ou cancelar o processo."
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
    return processo
