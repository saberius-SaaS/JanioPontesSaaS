"""
Schemas Pydantic para o Módulo de Comunicação Interna.
"""
from datetime import datetime
from typing import List, Optional, Any, Dict
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict

from app.models.comunicacao_interna import PrioridadeComunicacao, StatusComunicacao, PapelParticipante


class ParticipanteBase(BaseModel):
    usuario_id: UUID
    papel: PapelParticipante = PapelParticipante.DESTINATARIO_PRINCIPAL


class ParticipanteOut(ParticipanteBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    usuario_nome: Optional[str] = None
    usuario_email: Optional[str] = None
    lido: bool = False
    lido_em: Optional[datetime] = None
    ciente: bool = False
    ciente_em: Optional[datetime] = None


class MensagemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    comunicacao_id: UUID
    usuario_id: UUID
    usuario_nome: Optional[str] = None
    conteudo: str
    anexos_json: Optional[List[Dict[str, Any]]] = None
    criado_em: datetime


class ComunicacaoCreate(BaseModel):
    titulo: str = Field(..., min_length=3, max_length=255)
    conteudo: str = Field(..., min_length=1)
    cliente_id: Optional[UUID] = None
    departamento_origem: str = Field(..., max_length=100)
    prioridade: PrioridadeComunicacao = PrioridadeComunicacao.NORMAL
    destinatarios_ids: List[UUID] = Field(..., min_length=1)
    copias_ids: List[UUID] = Field(default_factory=list)


class ComunicacaoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    codigo: str
    titulo: str
    cliente_id: Optional[UUID] = None
    cliente_nome: Optional[str] = None
    criado_por_id: UUID
    criado_por_nome: Optional[str] = None
    departamento_origem: str
    prioridade: PrioridadeComunicacao
    status: StatusComunicacao
    criado_em: datetime
    atualizado_em: Optional[datetime] = None
    
    total_mensagens: int = 0
    participantes: List[ParticipanteOut] = []
    
    # Status individual para o usuário que consultou
    meu_papel: Optional[str] = None
    minha_leitura: bool = False
    minha_ciencia: bool = False
