"""Modelos SQLAlchemy da camada gerencial (Contas Bancárias, Plano de Contas, De-Para Omie e Movimentações)."""
import uuid
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID

from app.core.timezone import agora_br
from app.models.base import Base


class FinanceiroContaBancaria(Base):
    __tablename__ = "financeiro_contas_bancarias"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    nome = Column(String(120), nullable=False)
    banco_codigo = Column(String(16), nullable=True)
    agencia = Column(String(20), nullable=True)
    conta = Column(String(32), nullable=True)
    codigo_conta_omie = Column(String(64), nullable=True, index=True)
    tipo = Column(String(24), nullable=False, default="corrente")
    saldo_inicial = Column(Numeric(14, 2), nullable=False, default=0)
    saldo_inicial_data = Column(Date, nullable=True)
    ativa = Column(Boolean, nullable=False, default=True)
    atualizado_em = Column(DateTime(timezone=True), default=agora_br, onupdate=agora_br, nullable=False)


class FinanceiroPlanoConta(Base):
    __tablename__ = "financeiro_plano_contas"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    codigo = Column(String(32), nullable=False, index=True)
    tradutor = Column(String(32), nullable=True, index=True)
    nome = Column(String(150), nullable=False)
    tipo = Column(String(24), nullable=False, index=True)  # receita, deducao, custo, despesa, imposto, resultado
    natureza = Column(String(16), nullable=False, default="devedora")  # credora | devedora
    acumulador = Column(String(32), nullable=True, index=True)
    conta_pai_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_plano_contas.id", ondelete="SET NULL"), nullable=True)
    aceita_lancamento = Column(Boolean, nullable=False, default=True)
    ativa = Column(Boolean, nullable=False, default=True)
    atualizado_em = Column(DateTime(timezone=True), default=agora_br, onupdate=agora_br, nullable=False)


class FinanceiroDeParaOmie(Base):
    __tablename__ = "financeiro_depara_omie"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    codigo_categoria_omie = Column(String(64), nullable=False, index=True)
    nome_categoria_omie = Column(String(150), nullable=True)
    plano_conta_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_plano_contas.id", ondelete="CASCADE"), nullable=False)
    atualizado_em = Column(DateTime(timezone=True), default=agora_br, onupdate=agora_br, nullable=False)


class FinanceiroMovimentacao(Base):
    __tablename__ = "financeiro_movimentacoes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    conta_bancaria_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_contas_bancarias.id", ondelete="CASCADE"), nullable=False, index=True)
    plano_conta_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_plano_contas.id", ondelete="SET NULL"), nullable=True, index=True)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="SET NULL"), nullable=True)
    titulo_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_titulos.id", ondelete="SET NULL"), nullable=True)
    origem = Column(String(24), nullable=False, default="manual", index=True)  # omie, ofx, manual, transferencia
    tipo = Column(String(16), nullable=False, index=True)  # entrada | saida
    valor = Column(Numeric(14, 2), nullable=False)
    data_competencia = Column(Date, nullable=False, index=True)
    data_caixa = Column(Date, nullable=True, index=True)
    descricao = Column(Text, nullable=False)
    identificador_externo = Column(String(128), nullable=True, index=True)
    transferencia_grupo_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    afeta_resultado = Column(Boolean, nullable=False, default=True)
    conciliado = Column(Boolean, nullable=False, default=False)
    criado_por = Column(String(128), nullable=False, default="sistema")
    criado_em = Column(DateTime(timezone=True), default=agora_br, nullable=False)


class FinanceiroMovimentacaoClassificacao(Base):
    __tablename__ = "financeiro_movimentacoes_classificacoes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    movimentacao_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_movimentacoes.id", ondelete="CASCADE"), nullable=False, index=True)
    plano_conta_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_plano_contas.id", ondelete="RESTRICT"), nullable=False, index=True)
    valor = Column(Numeric(14, 2), nullable=False)
    descricao = Column(String(255), nullable=True)
    criado_em = Column(DateTime(timezone=True), default=agora_br, nullable=False)


class FinanceiroRegraClassificacao(Base):
    __tablename__ = "financeiro_regras_classificacao"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    nome = Column(String(120), nullable=True)
    texto_contem = Column(String(180), nullable=False)
    tipo_movimento = Column(String(16), nullable=True)  # entrada | saida | None (ambos)
    plano_conta_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_plano_contas.id", ondelete="CASCADE"), nullable=False)
    prioridade = Column(Integer, nullable=False, default=100)
    ativa = Column(Boolean, nullable=False, default=True)
    atualizado_em = Column(DateTime(timezone=True), default=agora_br, onupdate=agora_br, nullable=False)


class FinanceiroFornecedor(Base):
    __tablename__ = "financeiro_fornecedores"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    nome = Column(String(180), nullable=False, index=True)
    cnpj_cpf = Column(String(20), nullable=True, index=True)
    plano_conta_id = Column(UUID(as_uuid=True), ForeignKey("financeiro_plano_contas.id", ondelete="SET NULL"), nullable=True)
    telefone = Column(String(40), nullable=True)
    email = Column(String(180), nullable=True)
    observacoes = Column(Text, nullable=True)
    ativo = Column(Boolean, nullable=False, default=True)
    atualizado_em = Column(DateTime(timezone=True), default=agora_br, onupdate=agora_br, nullable=False)
