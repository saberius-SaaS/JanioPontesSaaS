"""Modelos SQLAlchemy do espelho financeiro integrado à Omie."""
import uuid
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import Base
from app.core.timezone import agora_br


class OmieClienteVinculo(Base):
    __tablename__ = "omie_clientes_vinculo"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    codigo_cliente_omie = Column(String(64), nullable=False, index=True)
    cnpj_cpf = Column(String(20), nullable=False, index=True)
    sincronizado_em = Column(DateTime(timezone=True), default=agora_br, nullable=False)


class FinanceiroContrato(Base):
    __tablename__ = "financeiro_contratos"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    origem = Column(String(24), nullable=False, default="omie", index=True)  # saas, omie, itau, cef, manual
    codigo_contrato_omie = Column(String(64), nullable=True, unique=True, index=True)
    numero_contrato = Column(String(64), nullable=True)
    descricao = Column(String(255), nullable=True)
    plano_conta_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_plano_contas.id", ondelete="SET NULL"), nullable=True)
    valor_mensal = Column(Numeric(12, 2), nullable=False, default=0)
    dia_vencimento = Column(Integer, nullable=True)
    status = Column(String(32), nullable=False, default="ativo")
    vigencia_inicio = Column(Date, nullable=True)
    vigencia_fim = Column(Date, nullable=True)
    atualizado_em = Column(DateTime(timezone=True), default=agora_br, onupdate=agora_br, nullable=False)


class FinanceiroTitulo(Base):
    __tablename__ = "financeiro_titulos"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    natureza = Column(String(16), nullable=False, default="receber", index=True)  # receber | pagar
    origem = Column(String(24), nullable=False, default="omie", index=True)  # saas, omie, itau, cef, manual
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=True, index=True)
    fornecedor_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_fornecedores.id", ondelete="SET NULL"), nullable=True, index=True)
    fornecedor_nome = Column(String(180), nullable=True)
    contrato_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_contratos.id", ondelete="SET NULL"), nullable=True)
    plano_conta_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_plano_contas.id", ondelete="SET NULL"), nullable=True, index=True)
    conta_bancaria_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_contas_bancarias.id", ondelete="SET NULL"), nullable=True)
    codigo_lancamento_omie = Column(String(64), nullable=True, unique=True, index=True)
    numero_documento = Column(String(64), nullable=True)
    descricao = Column(Text, nullable=True)
    parcela = Column(String(24), nullable=True)
    valor = Column(Numeric(12, 2), nullable=False, default=0)
    juros = Column(Numeric(12, 2), nullable=False, default=0)
    desconto = Column(Numeric(12, 2), nullable=False, default=0)
    valor_pago = Column(Numeric(12, 2), nullable=True)
    data_vencimento = Column(Date, nullable=False, index=True)
    data_pagamento = Column(Date, nullable=True)
    status = Column(String(32), nullable=False, default="aberto", index=True)
    codigo_barras = Column(String(128), nullable=True)
    link_boleto = Column(Text, nullable=True)
    pix_copia_cola = Column(Text, nullable=True)
    atualizado_em = Column(DateTime(timezone=True), default=agora_br, onupdate=agora_br, nullable=False)


class FinanceiroNFSe(Base):
    __tablename__ = "financeiro_nfse"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    titulo_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_titulos.id", ondelete="SET NULL"), nullable=True)
    codigo_nfse_omie = Column(String(64), nullable=False, unique=True, index=True)
    numero_nfse = Column(String(64), nullable=True)
    rps = Column(String(64), nullable=True)
    valor = Column(Numeric(12, 2), nullable=False, default=0)
    data_emissao = Column(Date, nullable=True)
    status = Column(String(32), nullable=False, default="emitida")
    url_pdf = Column(Text, nullable=True)
    url_xml = Column(Text, nullable=True)
    atualizado_em = Column(DateTime(timezone=True), default=agora_br, onupdate=agora_br, nullable=False)


class OmieWebhookLog(Base):
    __tablename__ = "omie_webhook_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    evento = Column(String(128), nullable=False, index=True)
    payload_resumo = Column(Text, nullable=True)
    processado = Column(Boolean, nullable=False, default=False)
    erro = Column(Text, nullable=True)
    recebido_em = Column(DateTime(timezone=True), default=agora_br, nullable=False)


class OmieSyncLog(Base):
    __tablename__ = "omie_sync_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    tipo_sync = Column(String(64), nullable=False, index=True)
    status = Column(String(32), nullable=False, index=True)
    vinculados = Column(Integer, nullable=False, default=0)
    ignorados = Column(Integer, nullable=False, default=0)
    erro_detalhe = Column(Text, nullable=True)
    executado_por = Column(String(128), nullable=False, default="sistema")
    executado_em = Column(DateTime(timezone=True), default=agora_br, nullable=False)
