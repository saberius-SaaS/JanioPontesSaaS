"""
Modelo: Contatos (Pessoas de contato vinculadas a clientes, fornecedores, parceiros ou órgãos)
"""
from sqlalchemy import Column, String, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import Base, TenantMixin, gerar_uuid


class Contato(TenantMixin, Base):
    __tablename__ = "contatos"
    __table_args__ = {"comment": "Contatos unificados para atendimento WhatsApp e CRM"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)

    nome = Column(String(255), nullable=False, index=True, comment="Nome do contato")
    telefone = Column(String(50), nullable=False, index=True, comment="Telefone/WhatsApp formato E.164 ou limpo")
    email = Column(String(255), nullable=True, comment="E-mail de contato")
    cargo_funcao = Column(String(100), nullable=True, comment="Cargo ou função (ex: Gerente Financeiro, Contador, Vendedor)")
    tipo = Column(
        String(50), 
        nullable=False, 
        default="CLIENTE_VINCULADO", 
        comment="Tipo: CLIENTE_VINCULADO, FORNECEDOR, PARCEIRO, ORGAO_PUBLICO, PROSPECT, OUTROS"
    )

    cliente_id = Column(
        UUID(as_uuid=True), 
        ForeignKey("clientes.id", ondelete="SET NULL"), 
        nullable=True, 
        index=True, 
        comment="Cliente/Empresa vinculada se for contato de cliente"
    )

    observacoes = Column(Text, nullable=True, comment="Observações internas sobre este contato")
