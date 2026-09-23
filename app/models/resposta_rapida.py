"""
Modelo: Respostas Rápidas (Cadastro por Usuário)
Mapeamento: respostas_rapidas
"""
from sqlalchemy import Column, String, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.models.base import Base, TenantMixin, gerar_uuid


class RespostaRapida(TenantMixin, Base):
    __tablename__ = "respostas_rapidas"
    __table_args__ = {"comment": "Cadastro de respostas rápidas por usuário"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    usuario_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id"), nullable=False, index=True)
    atalho = Column(String(50), nullable=False, comment="Atalho rápido (ex: /bomdia)")
    titulo = Column(String(100), nullable=False, comment="Título de identificação")
    conteudo = Column(Text, nullable=False, comment="Texto da resposta rápida")

    usuario = relationship("Usuario", backref="respostas_rapidas")
