"""
Modelo: Processos Internos e Atuações
Gerencia demandas/pendências internas com atribuição a áreas e colaboradores, prazos e histórico de atuações.
"""
from enum import Enum as PyEnum
from sqlalchemy import Column, String, Text, ForeignKey, Enum, DateTime, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.models.base import Base, TenantMixin, gerar_uuid


class PrioridadeProcesso(str, PyEnum):
    BAIXA = "BAIXA"
    MEDIA = "MEDIA"
    ALTA = "ALTA"
    CRITICA = "CRITICA"

    def __str__(self):
        return self.value


class StatusProcesso(str, PyEnum):
    ABERTO = "ABERTO"
    EM_ANDAMENTO = "EM_ANDAMENTO"
    AGUARDANDO_CLIENTE = "AGUARDANDO_CLIENTE"
    AGUARDANDO_OUTRA_AREA = "AGUARDANDO_OUTRA_AREA"
    CONCLUIDO = "CONCLUIDO"
    CANCELADO = "CANCELADO"

    def __str__(self):
        return self.value


class VisibilidadeProcesso(str, PyEnum):
    ABERTO = "ABERTO"
    RESTRITO = "RESTRITO"

    def __str__(self):
        return self.value


class ProcessoInterno(TenantMixin, Base):
    __tablename__ = "processos_internos"
    __table_args__ = {"comment": "Processos internos e pendências entre áreas"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    codigo = Column(String(50), nullable=False, unique=True, index=True, comment="Código amigável ex: PROC-2026-0001")
    titulo = Column(String(255), nullable=False, comment="Título/Assunto da pendência")
    descricao = Column(Text, nullable=False, comment="Descrição detalhada do problema ou solicitação")
    
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="SET NULL"), nullable=True, index=True, comment="Cliente vinculado (opcional)")
    area_atual = Column(String(100), nullable=False, index=True, comment="Área/Setor atualmente responsável (Fiscal, Contábil, DP, etc.)")
    responsavel_atual_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True, index=True, comment="Colaborador responsável atual")
    criado_por_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False, index=True, comment="Usuário que abriu o processo")
    
    prioridade = Column(Enum(PrioridadeProcesso), nullable=False, default=PrioridadeProcesso.MEDIA, comment="Prioridade do processo")
    status = Column(Enum(StatusProcesso), nullable=False, default=StatusProcesso.ABERTO, index=True, comment="Status atual do processo")
    visibilidade = Column(Enum(VisibilidadeProcesso), nullable=False, default=VisibilidadeProcesso.ABERTO, index=True, comment="Visibilidade: ABERTO (todos) ou RESTRITO (Admin/Gestor/Envolvidos)")
    
    data_limite = Column(DateTime(timezone=True), nullable=True, comment="SLA/Prazo global do processo")
    prazo_etapa = Column(DateTime(timezone=True), nullable=True, comment="Prazo limite para a atuação da área/responsável atual")

    # Relacionamentos
    cliente = relationship("Cliente", foreign_keys=[cliente_id])
    responsavel_atual = relationship("Usuario", foreign_keys=[responsavel_atual_id])
    criado_por = relationship("Usuario", foreign_keys=[criado_por_id])
    atuacoes = relationship("ProcessoAtuacao", back_populates="processo", order_by="ProcessoAtuacao.criado_em.asc()", cascade="all, delete-orphan")


class ProcessoAtuacao(TenantMixin, Base):
    __tablename__ = "processo_atuacoes"
    __table_args__ = {"comment": "Histórico de trâmites e atuações nos processos internos"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    processo_id = Column(UUID(as_uuid=True), ForeignKey("processos_internos.id", ondelete="CASCADE"), nullable=False, index=True)
    usuario_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False, comment="Usuário que realizou a atuação")

    area_origem = Column(String(100), nullable=False, comment="Área onde o processo estava")
    area_destino = Column(String(100), nullable=True, comment="Área para a qual o processo foi direcionado (se alterada)")
    
    responsavel_anterior_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    responsavel_destino_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)

    descricao = Column(Text, nullable=False, comment="Parecer / Despacho da atuação")
    anexos_json = Column(JSON, nullable=True, comment="Lista de URLs/anexos fornecidos")

    status_anterior = Column(Enum(StatusProcesso), nullable=True)
    status_novo = Column(Enum(StatusProcesso), nullable=False)

    # Relacionamentos
    processo = relationship("ProcessoInterno", back_populates="atuacoes")
    usuario = relationship("Usuario", foreign_keys=[usuario_id])
    responsavel_anterior = relationship("Usuario", foreign_keys=[responsavel_anterior_id])
    responsavel_destino = relationship("Usuario", foreign_keys=[responsavel_destino_id])
