from sqlalchemy import Column, String, Text, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
from app.models.base import Base, TenantMixin, gerar_uuid

class SessaoChatCFO(TenantMixin, Base):
    __tablename__ = "sessoes_chat_cfo"
    __table_args__ = {"comment": "Sessões de chat do CFO Virtual (Isolado por Tenant)"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True, comment="FK para clientes.id")
    cliente_obj = relationship("Cliente", foreign_keys=[cliente_id])

    @property
    def cliente(self):
        return self.cliente_obj.cliente if self.cliente_obj else None
    email_usuario = Column(String(255), nullable=False, index=True, comment="Email do usuário no portal logado")

class MensagemChatCFO(TenantMixin, Base):
    __tablename__ = "mensagens_chat_cfo"
    __table_args__ = {"comment": "Mensagens de chat vinculadas a uma sessão do CFO Virtual"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    sessao_id = Column(UUID(as_uuid=True), ForeignKey("sessoes_chat_cfo.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False, comment="user ou model")
    conteudo = Column(Text, nullable=False, comment="Conteúdo da mensagem")
