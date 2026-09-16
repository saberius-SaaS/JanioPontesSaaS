"""
Schemas Pydantic para a funcionalidade de Processos Internos.
"""
from datetime import datetime
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, Field

from app.models.processo_interno import PrioridadeProcesso, StatusProcesso, VisibilidadeProcesso


# --- Schemas de Atuação ---
class ProcessoAtuacaoBase(BaseModel):
    descricao: str = Field(..., description="Parecer ou despacho da atuação")
    area_destino: Optional[str] = Field(None, description="Nova área de destino (se alterada)")
    responsavel_destino_id: Optional[UUID] = Field(None, description="Novo responsável de destino (se alterado)")
    status_novo: StatusProcesso = Field(..., description="Novo status do processo")
    anexos_json: Optional[List[str]] = Field(default=[], description="Lista de URLs de anexos")
    prazo_etapa: Optional[datetime] = Field(None, description="Novo prazo da etapa atual (se alterado)")


class ProcessoAtuacaoCreate(ProcessoAtuacaoBase):
    pass


class UsuarioSimpleOut(BaseModel):
    id: UUID
    nome: str
    email: str

    class Config:
        from_attributes = True


class ProcessoAtuacaoOut(ProcessoAtuacaoBase):
    id: UUID
    processo_id: UUID
    usuario_id: UUID
    usuario: Optional[UsuarioSimpleOut] = None
    area_origem: str
    responsavel_anterior_id: Optional[UUID] = None
    responsavel_anterior: Optional[UsuarioSimpleOut] = None
    responsavel_destino: Optional[UsuarioSimpleOut] = None
    status_anterior: Optional[StatusProcesso] = None
    criado_em: datetime

    class Config:
        from_attributes = True


# --- Schemas de Processo Interno ---
class ProcessoInternoBase(BaseModel):
    titulo: str = Field(..., min_length=3, max_length=255, description="Assunto/Título do processo")
    descricao: str = Field(..., description="Descrição inicial detalhada")
    cliente_id: Optional[UUID] = Field(None, description="ID do cliente vinculado (opcional)")
    area_atual: str = Field(..., description="Área inicial responsável (Fiscal, DP, Financeiro, etc.)")
    responsavel_atual_id: Optional[UUID] = Field(None, description="Usuário responsável inicial")
    prioridade: PrioridadeProcesso = Field(default=PrioridadeProcesso.MEDIA)
    visibilidade: VisibilidadeProcesso = Field(default=VisibilidadeProcesso.ABERTO, description="ABERTO ou RESTRITO")
    data_limite: Optional[datetime] = Field(None, description="Prazo global para resolução")
    prazo_etapa: Optional[datetime] = Field(None, description="Prazo limite para a etapa atual")


class ProcessoInternoCreate(ProcessoInternoBase):
    pass


class ProcessoInternoUpdate(BaseModel):
    titulo: Optional[str] = None
    prioridade: Optional[PrioridadeProcesso] = None
    data_limite: Optional[datetime] = None


class ClienteSimpleOut(BaseModel):
    id: UUID
    nome_razao_social: str
    cnpj_cpf: Optional[str] = None

    class Config:
        from_attributes = True


class ProcessoInternoOut(ProcessoInternoBase):
    id: UUID
    codigo: str
    criado_por_id: UUID
    status: StatusProcesso
    criado_em: datetime
    atualizado_em: datetime

    cliente: Optional[ClienteSimpleOut] = None
    responsavel_atual: Optional[UsuarioSimpleOut] = None
    criado_por: Optional[UsuarioSimpleOut] = None
    atuacoes: List[ProcessoAtuacaoOut] = []

    class Config:
        from_attributes = True
