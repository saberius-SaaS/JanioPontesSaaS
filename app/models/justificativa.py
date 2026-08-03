"""
Modelo: Ticket de Justificativa para Tarefas Atrasadas
"""
from sqlalchemy import Column, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
import enum

from app.models.base import Base, TenantMixin, gerar_uuid


class StatusJustificativa(str, enum.Enum):
    PENDENTE = "PENDENTE"
    APROVADO = "APROVADO"
    REJEITADO = "REJEITADO"


class TicketJustificativa(TenantMixin, Base):
    """Tickets de justificativas para tarefas entregues com atraso"""
    __tablename__ = "tickets_justificativa"
    __table_args__ = {"comment": "Tickets de validação de atrasos para isenção de penalidades"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    id_controle_tarefa = Column(String(50), nullable=False, index=True, comment="Referência ao id_controle da Tarefa")
    
    tarefa_id = Column(UUID(as_uuid=True), ForeignKey("tarefas.id", ondelete="CASCADE"), nullable=True, index=True, comment="FK para tarefas.id")
    tarefa_obj = relationship("Tarefa", foreign_keys=[tarefa_id])
    
    solicitante_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True, comment="Usuário que enviou a justificativa")
    
    justificativa_texto = Column(Text, nullable=False, comment="Explicação do atraso informada pelo usuário")
    arquivos_evidencia = Column(Text, nullable=True, comment="URLs dos comprovantes separados por pipe (|)")
    
    status = Column(String(20), nullable=False, default=StatusJustificativa.PENDENTE.value, index=True, comment="PENDENTE, APROVADO, REJEITADO")
    
    avaliador_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True, comment="Admin que avaliou o ticket")
    data_avaliacao = Column(DateTime(timezone=True), nullable=True, comment="Data e hora da avaliação")
    motivo_decisao = Column(Text, nullable=True, comment="Notas do admin ao aprovar ou rejeitar")
