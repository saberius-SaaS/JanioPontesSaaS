"""
Modelo: Central de Comunicação Interna e Alinhamentos (Threads)
Gerencia conversas colaborativas entre usuários e departamentos com registro de leitura e ciência.
"""
from enum import Enum as PyEnum
from sqlalchemy import Column, String, Text, ForeignKey, Enum, DateTime, Boolean, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.models.base import Base, TenantMixin, gerar_uuid


class PrioridadeComunicacao(str, PyEnum):
    NORMAL = "NORMAL"
    URGENTE = "URGENTE"
    ALERTA = "ALERTA"

    def __str__(self):
        return self.value


class StatusComunicacao(str, PyEnum):
    ABERTO = "ABERTO"
    CONCLUIDO = "CONCLUIDO"
    ARQUIVADO = "ARQUIVADO"

    def __str__(self):
        return self.value


class PapelParticipante(str, PyEnum):
    CRIADOR = "CRIADOR"
    DESTINATARIO_PRINCIPAL = "DESTINATARIO_PRINCIPAL"
    COPIA_CIENCIA = "COPIA_CIENCIA"

    def __str__(self):
        return self.value


class ComunicacaoInterna(TenantMixin, Base):
    __tablename__ = "comunicacoes_internas"
    __table_args__ = {"comment": "Tópicos de comunicação interna e alinhamentos interdepartamentais"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    codigo = Column(String(50), nullable=False, unique=True, index=True, comment="Código amigável ex: COM-2026-0001")
    titulo = Column(String(255), nullable=False, comment="Assunto da comunicação")
    
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="SET NULL"), nullable=True, index=True, comment="Cliente vinculado (opcional)")
    criado_por_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False, index=True, comment="Usuário que iniciou a comunicação")
    departamento_origem = Column(String(100), nullable=False, index=True, comment="Departamento do emissor (Fiscal, Contábil, DP, etc.)")
    
    prioridade = Column(Enum(PrioridadeComunicacao), nullable=False, default=PrioridadeComunicacao.NORMAL, comment="Prioridade")
    status = Column(Enum(StatusComunicacao), nullable=False, default=StatusComunicacao.ABERTO, index=True, comment="Status da thread")

    # Relacionamentos
    cliente = relationship("Cliente", foreign_keys=[cliente_id])
    criado_por = relationship("Usuario", foreign_keys=[criado_por_id])
    participantes = relationship("ComunicacaoParticipante", back_populates="comunicacao", cascade="all, delete-orphan")
    mensagens = relationship("ComunicacaoMensagem", back_populates="comunicacao", order_by="ComunicacaoMensagem.criado_em.desc()", cascade="all, delete-orphan")

    @property
    def total_participantes(self) -> int:
        return len(self.participantes) if self.participantes else 0

    @property
    def total_lidos(self) -> int:
        return sum(1 for p in self.participantes if p.lido) if self.participantes else 0

    @property
    def total_nao_lidos(self) -> int:
        return sum(1 for p in self.participantes if not p.lido) if self.participantes else 0

    @property
    def total_cientes(self) -> int:
        return sum(1 for p in self.participantes if p.ciente) if self.participantes else 0

    @property
    def total_pendentes_ciencia(self) -> int:
        return sum(1 for p in self.participantes if not p.ciente) if self.participantes else 0


class ComunicacaoParticipante(TenantMixin, Base):
    __tablename__ = "comunicacao_participantes"
    __table_args__ = {"comment": "Participantes e status de leitura/ciência da comunicação"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    comunicacao_id = Column(UUID(as_uuid=True), ForeignKey("comunicacoes_internas.id", ondelete="CASCADE"), nullable=False, index=True)
    usuario_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    
    papel = Column(Enum(PapelParticipante), nullable=False, default=PapelParticipante.DESTINATARIO_PRINCIPAL, comment="Papel no tópico")
    lido = Column(Boolean, nullable=False, default=False, comment="Indica se o usuário já abriu a comunicação")
    lido_em = Column(DateTime(timezone=True), nullable=True, comment="Data/hora da primeira leitura")
    
    ciente = Column(Boolean, nullable=False, default=False, comment="Indica se o usuário confirmou ciência formal")
    ciente_em = Column(DateTime(timezone=True), nullable=True, comment="Data/hora do registro de ciência")

    # Relacionamentos
    comunicacao = relationship("ComunicacaoInterna", back_populates="participantes")
    usuario = relationship("Usuario", foreign_keys=[usuario_id])


class ComunicacaoMensagem(TenantMixin, Base):
    __tablename__ = "comunicacao_mensagens"
    __table_args__ = {"comment": "Mensagens e réplicas da thread de comunicação"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    comunicacao_id = Column(UUID(as_uuid=True), ForeignKey("comunicacoes_internas.id", ondelete="CASCADE"), nullable=False, index=True)
    usuario_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False, index=True, comment="Autor da mensagem")
    
    conteudo = Column(Text, nullable=False, comment="Texto da mensagem")
    anexos_json = Column(JSON, nullable=True, comment="Lista de metadados de anexos: [{'nome': '...', 'url': '...', 'tamanho': 123}]")

    # Relacionamentos
    comunicacao = relationship("ComunicacaoInterna", back_populates="mensagens")
    usuario = relationship("Usuario", foreign_keys=[usuario_id])
