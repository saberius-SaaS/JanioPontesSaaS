"""
Serviço de Negócio para Central de Comunicação Interna e Alinhamentos.
Regras de permissão, auditoria, threads, anexos e carimbo de ciência formal.
"""
from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID
import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc, or_, and_

from app.models.comunicacao_interna import (
    ComunicacaoInterna,
    ComunicacaoParticipante,
    ComunicacaoMensagem,
    PrioridadeComunicacao,
    StatusComunicacao,
    PapelParticipante
)
from app.models.usuario import Usuario
from app.schemas.comunicacao_interna import ComunicacaoCreate
from app.core.timezone import agora_br

logger = logging.getLogger(__name__)


def gerar_codigo_comunicacao(db: Session, tenant_id: UUID) -> str:
    """Gera um código sequencial no formato COM-YYYY-XXXX para o tenant."""
    ano_atual = agora_br().year
    prefixo = f"COM-{ano_atual}-"
    
    ultimo = (
        db.query(ComunicacaoInterna)
        .filter(ComunicacaoInterna.codigo.like(f"{prefixo}%"))
        .order_by(desc(ComunicacaoInterna.codigo))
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


def usuario_tem_acesso_comunicacao(comunicacao: ComunicacaoInterna, usuario: Usuario) -> bool:
    """
    Valida regra de acesso:
    - ADMIN / MASTER: acesso irrestrito para auditoria.
    - USER: apenas se for o criador ou participante (destinatário direto / cópia).
    """
    if usuario.nivel in ["ADMIN", "MASTER"]:
        return True
        
    if comunicacao.criado_por_id == usuario.id:
        return True
        
    for part in comunicacao.participantes:
        if part.usuario_id == usuario.id:
            return True
            
    return False


def criar_comunicacao(
    db: Session,
    tenant_id: UUID,
    usuario_atual: Usuario,
    dados: ComunicacaoCreate,
    anexos_iniciais: Optional[List[Dict[str, Any]]] = None
) -> ComunicacaoInterna:
    """Cria uma nova thread de comunicação com participantes e mensagem inicial."""
    codigo = gerar_codigo_comunicacao(db, tenant_id)
    agora = agora_br()

    comunicacao = ComunicacaoInterna(
        tenant_id=tenant_id,
        codigo=codigo,
        titulo=dados.titulo,
        cliente_id=dados.cliente_id,
        criado_por_id=usuario_atual.id,
        departamento_origem=dados.departamento_origem,
        prioridade=dados.prioridade,
        status=StatusComunicacao.ABERTO,
        criado_em=agora,
        atualizado_em=agora
    )
    db.add(comunicacao)
    db.flush()

    # Participante Criador (já nasce lido e com ciência concedida)
    p_criador = ComunicacaoParticipante(
        tenant_id=tenant_id,
        comunicacao_id=comunicacao.id,
        usuario_id=usuario_atual.id,
        papel=PapelParticipante.CRIADOR,
        lido=True,
        lido_em=agora,
        ciente=True,
        ciente_em=agora
    )
    db.add(p_criador)

    # Adiciona Destinatários Principais
    usuarios_adicionados = {usuario_atual.id}
    for dest_id in dados.destinatarios_ids:
        if dest_id and dest_id not in usuarios_adicionados:
            p_dest = ComunicacaoParticipante(
                tenant_id=tenant_id,
                comunicacao_id=comunicacao.id,
                usuario_id=dest_id,
                papel=PapelParticipante.DESTINATARIO_PRINCIPAL,
                lido=False,
                ciente=False
            )
            db.add(p_dest)
            usuarios_adicionados.add(dest_id)

    # Adiciona Cópias (Ciência)
    for copia_id in (dados.copias_ids or []):
        if copia_id and copia_id not in usuarios_adicionados:
            p_copia = ComunicacaoParticipante(
                tenant_id=tenant_id,
                comunicacao_id=comunicacao.id,
                usuario_id=copia_id,
                papel=PapelParticipante.COPIA_CIENCIA,
                lido=False,
                ciente=False
            )
            db.add(p_copia)
            usuarios_adicionados.add(copia_id)

    # Mensagem Inicial
    msg_inicial = ComunicacaoMensagem(
        tenant_id=tenant_id,
        comunicacao_id=comunicacao.id,
        usuario_id=usuario_atual.id,
        conteudo=dados.conteudo,
        anexos_json=anexos_iniciais or [],
        criado_em=agora
    )
    db.add(msg_inicial)

    db.commit()
    db.refresh(comunicacao)
    logger.info(f"[COMUNICACAO] Nova comunicação {comunicacao.codigo} criada por {usuario_atual.nome}")
    return comunicacao


def registrar_resposta(
    db: Session,
    tenant_id: UUID,
    comunicacao_id: UUID,
    usuario_atual: Usuario,
    conteudo: str,
    anexos: Optional[List[Dict[str, Any]]] = None
) -> ComunicacaoMensagem:
    """Adiciona uma réplica na thread da comunicação."""
    comunicacao = (
        db.query(ComunicacaoInterna)
        .options(joinedload(ComunicacaoInterna.participantes))
        .filter(ComunicacaoInterna.id == comunicacao_id, ComunicacaoInterna.tenant_id == tenant_id)
        .first()
    )
    if not comunicacao:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comunicação não encontrada.")

    if not usuario_tem_acesso_comunicacao(comunicacao, usuario_atual):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso não autorizado a esta comunicação.")

    agora = agora_br()
    nova_msg = ComunicacaoMensagem(
        tenant_id=tenant_id,
        comunicacao_id=comunicacao.id,
        usuario_id=usuario_atual.id,
        conteudo=conteudo,
        anexos_json=anexos or [],
        criado_em=agora
    )
    db.add(nova_msg)

    # Atualiza a data de movimentação da comunicação
    comunicacao.atualizado_em = agora

    # Para todos os demais participantes que não são o autor da resposta,
    # reseta o status de lido para que eles vejam a nova mensagem na listagem.
    # Para o autor da resposta, carimba automaticamente como lido e com ciência concedida.
    autor_no_quadro = False
    for p in comunicacao.participantes:
        if p.usuario_id != usuario_atual.id:
            p.lido = False
        else:
            p.lido = True
            p.lido_em = agora
            if not p.ciente:
                p.ciente = True
                p.ciente_em = agora
            autor_no_quadro = True

    if not autor_no_quadro:
        novo_p = ComunicacaoParticipante(
            tenant_id=tenant_id,
            comunicacao_id=comunicacao.id,
            usuario_id=usuario_atual.id,
            papel=PapelParticipante.COPIA_CIENCIA,
            lido=True,
            lido_em=agora,
            ciente=True,
            ciente_em=agora
        )
        db.add(novo_p)

    db.commit()
    db.refresh(nova_msg)
    return nova_msg


def marcar_como_lido(db: Session, tenant_id: UUID, comunicacao_id: UUID, usuario_id: UUID) -> bool:
    """Marca a comunicação como lida pelo usuário especificado."""
    part = (
        db.query(ComunicacaoParticipante)
        .filter(
            ComunicacaoParticipante.comunicacao_id == comunicacao_id,
            ComunicacaoParticipante.usuario_id == usuario_id,
            ComunicacaoParticipante.tenant_id == tenant_id
        )
        .first()
    )
    if not part:
        return False

    if not part.lido:
        part.lido = True
        part.lido_em = agora_br()
        db.commit()
    return True


def registrar_ciencia(db: Session, tenant_id: UUID, comunicacao_id: UUID, usuario_id: UUID) -> bool:
    """Registra formalmente a confirmação de ciência pelo usuário."""
    part = (
        db.query(ComunicacaoParticipante)
        .filter(
            ComunicacaoParticipante.comunicacao_id == comunicacao_id,
            ComunicacaoParticipante.usuario_id == usuario_id,
            ComunicacaoParticipante.tenant_id == tenant_id
        )
        .first()
    )
    if not part:
        return False

    agora = agora_br()
    part.ciente = True
    part.ciente_em = agora
    part.lido = True
    if not part.lido_em:
        part.lido_em = agora
        
    db.commit()
    return True


def adicionar_participantes(
    db: Session,
    tenant_id: UUID,
    comunicacao_id: UUID,
    novos_participantes: List[Dict[str, Any]],
    usuario_atual: Usuario
) -> List[ComunicacaoParticipante]:
    """Permite ao criador ou ADMIN adicionar novos participantes à thread."""
    comunicacao = (
        db.query(ComunicacaoInterna)
        .options(joinedload(ComunicacaoInterna.participantes))
        .filter(ComunicacaoInterna.id == comunicacao_id, ComunicacaoInterna.tenant_id == tenant_id)
        .first()
    )
    if not comunicacao:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comunicação não encontrada.")

    # Apenas o criador ou ADMIN/MASTER pode adicionar pessoas à conversa existente
    if usuario_atual.nivel not in ["ADMIN", "MASTER"] and comunicacao.criado_por_id != usuario_atual.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas o criador ou ADMIN pode adicionar participantes.")

    participantes_atuais = {p.usuario_id for p in comunicacao.participantes}
    inseridos = []

    for item in novos_participantes:
        u_id = item["usuario_id"]
        papel = item.get("papel", PapelParticipante.COPIA_CIENCIA)
        if u_id not in participantes_atuais:
            p = ComunicacaoParticipante(
                tenant_id=tenant_id,
                comunicacao_id=comunicacao.id,
                usuario_id=u_id,
                papel=papel,
                lido=False,
                ciente=False
            )
            db.add(p)
            participantes_atuais.add(u_id)
            inseridos.append(p)

    if inseridos:
        comunicacao.atualizado_em = agora_br()
        db.commit()

    return inseridos


def remover_participante(
    db: Session,
    tenant_id: UUID,
    comunicacao_id: UUID,
    usuario_id_para_remover: UUID,
    usuario_atual: Usuario
) -> bool:
    """
    Remove um participante de uma comunicação existente.
    Permissão: Criador ou ADMIN/MASTER.
    Restrições:
    - Proibido remover o criador original.
    - Se o participante já tiver enviado respostas na thread, as mensagens permanecem
      intactas no banco para preservar o histórico cronológico, mas o acesso futuro
      e as pendências são revogados com a remoção direta do participante.
    """
    comunicacao = (
        db.query(ComunicacaoInterna)
        .options(joinedload(ComunicacaoInterna.participantes))
        .filter(ComunicacaoInterna.id == comunicacao_id, ComunicacaoInterna.tenant_id == tenant_id)
        .first()
    )
    if not comunicacao:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comunicação não encontrada.")

    # Apenas o criador ou ADMIN/MASTER pode remover participantes
    if usuario_atual.nivel not in ["ADMIN", "MASTER"] and comunicacao.criado_por_id != usuario_atual.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas o criador ou ADMIN pode remover participantes.")

    # Não permitir remover o criador original da comunicação
    if comunicacao.criado_por_id == usuario_id_para_remover:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Não é permitido remover o criador original da comunicação.")

    part = (
        db.query(ComunicacaoParticipante)
        .filter(
            ComunicacaoParticipante.comunicacao_id == comunicacao_id,
            ComunicacaoParticipante.usuario_id == usuario_id_para_remover,
            ComunicacaoParticipante.tenant_id == tenant_id
        )
        .first()
    )
    if not part:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Participante não encontrado nesta comunicação.")

    if part.papel == PapelParticipante.CRIADOR:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Não é permitido remover o participante criador.")

    db.delete(part)
    comunicacao.atualizado_em = agora_br()
    db.commit()
    logger.info(f"[COMUNICACAO] Usuário {usuario_id_para_remover} removido da comunicação {comunicacao.codigo} por {usuario_atual.nome}")
    return True


def alterar_status_comunicacao(
    db: Session,
    tenant_id: UUID,
    comunicacao_id: UUID,
    novo_status: StatusComunicacao,
    usuario_atual: Usuario
) -> ComunicacaoInterna:
    """Conclui ou reabre uma comunicação."""
    comunicacao = (
        db.query(ComunicacaoInterna)
        .filter(ComunicacaoInterna.id == comunicacao_id, ComunicacaoInterna.tenant_id == tenant_id)
        .first()
    )
    if not comunicacao:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comunicação não encontrada.")

    # Somente criador ou ADMIN pode alterar o status
    if usuario_atual.nivel not in ["ADMIN", "MASTER"] and comunicacao.criado_por_id != usuario_atual.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas o criador ou ADMIN pode alterar o status.")

    comunicacao.status = novo_status
    comunicacao.atualizado_em = agora_br()
    db.commit()
    db.refresh(comunicacao)
    return comunicacao


def contar_pendencias_usuario(db: Session, tenant_id: UUID, usuario_id: UUID) -> int:
    """
    Retorna o total de comunicações ativas onde o usuário é participante
    e ainda não visualizou (lido=False) ou ainda não confirmou ciência (ciente=False).
    """
    return (
        db.query(ComunicacaoParticipante)
        .join(ComunicacaoInterna, ComunicacaoParticipante.comunicacao_id == ComunicacaoInterna.id)
        .filter(
            ComunicacaoParticipante.tenant_id == tenant_id,
            ComunicacaoParticipante.usuario_id == usuario_id,
            ComunicacaoInterna.status == StatusComunicacao.ABERTO,
            or_(
                ComunicacaoParticipante.lido == False,
                ComunicacaoParticipante.ciente == False
            )
        )
        .count()
    )
