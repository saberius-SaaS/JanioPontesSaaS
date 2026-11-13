"""
Modelos SQLAlchemy para o Módulo de Gestão Financeira, Limites e Livro Caixa MEI.
Tabelas:
  - mei_parametros_fiscais: Parâmetros e limites legais vigentes por ano
  - mei_controles_anuais: Termômetro e indicadores de teto por cliente e exercício
  - mei_movimentacoes_caixa: Lançamentos e extrato do Livro Caixa
  - mei_relatorios_mensais: Relatório Mensal de Receitas Brutas (Resolução CGSN nº 140/2018)
  - mei_regras_classificacao: Regras e padrões aprendidos para auto-classificação de extratos
"""
from sqlalchemy import Column, Integer, String, Text, Date, DateTime, Numeric, Boolean, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.models.base import Base, TenantMixin, gerar_uuid


class MeiParametroFiscal(TenantMixin, Base):
    """
    Parametrização dinâmica dos limites legais do MEI por ano-calendário.
    Evita hardcode de limites fiscais e permite adequação instantânea a alterações legislativas.
    """
    __tablename__ = "mei_parametros_fiscais"
    __table_args__ = (
        Index("ix_mei_param_tenant_ano", "tenant_id", "ano_calendario", unique=True),
        {"comment": "Parâmetros e limites legais vigentes do MEI por exercício"}
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    ano_calendario = Column(Integer, nullable=False, index=True, comment="Ano-calendário de referência")
    teto_anual = Column(Numeric(12, 2), nullable=False, default=81000.00, comment="Teto de faturamento anual integral")
    teto_mensal_proporcional = Column(Numeric(12, 2), nullable=False, default=6750.00, comment="Teto mensal para cálculo proporcional")
    tolerancia_excesso_percentual = Column(Numeric(5, 2), nullable=False, default=20.00, comment="Percentual de tolerância para desenquadramento no ano seguinte (ex: 20%)")
    aliquota_presuncao_comercio = Column(Numeric(5, 2), nullable=False, default=8.00, comment="Alíquota presunção IRPF Comércio/Indústria")
    aliquota_presuncao_transporte = Column(Numeric(5, 2), nullable=False, default=16.00, comment="Alíquota presunção IRPF Transporte Passageiros")
    aliquota_presuncao_servicos = Column(Numeric(5, 2), nullable=False, default=32.00, comment="Alíquota presunção IRPF Serviços em Geral")
    descricao_legislacao = Column(String(255), nullable=True, default="Resolução CGSN nº 140/2018", comment="Base legal de referência")
    ativo = Column(Boolean, nullable=False, default=True, comment="Indica se a regra está ativa")

    controles = relationship("MeiControleAnual", back_populates="parametro_fiscal")


class MeiControleAnual(TenantMixin, Base):
    """
    Controle anual e termômetro de faturamento de cada MEI na carteira.
    Armazena o limite proporcional específico, faturamento acumulado e status de risco.
    """
    __tablename__ = "mei_controles_anuais"
    __table_args__ = (
        Index("ix_mei_controle_cliente_ano", "tenant_id", "cliente_id", "ano_calendario", unique=True),
        {"comment": "Termômetro e indicadores de limite de faturamento anual por MEI"}
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    parametro_fiscal_id = Column(UUID(as_uuid=True), ForeignKey("mei_parametros_fiscais.id", ondelete="SET NULL"), nullable=True)
    ano_calendario = Column(Integer, nullable=False, index=True, comment="Ano de apuração")
    data_inicio_atividade = Column(Date, nullable=True, comment="Data de abertura ou enquadramento para proporcionalidade")
    meses_ativos = Column(Integer, nullable=False, default=12, comment="Quantidade de meses ativos no ano")
    limite_faturamento_anual = Column(Numeric(12, 2), nullable=False, default=81000.00, comment="Teto de faturamento vigente para este MEI no ano")
    faturamento_acumulado = Column(Numeric(12, 2), nullable=False, default=0.00, comment="Total de receitas brutas acumuladas no exercício")
    despesas_acumuladas = Column(Numeric(12, 2), nullable=False, default=0.00, comment="Total de despesas operacionais acumuladas")
    lucro_contabil_acumulado = Column(Numeric(12, 2), nullable=False, default=0.00, comment="Lucro contábil apurado (receitas - despesas)")
    percentual_atingido = Column(Numeric(5, 2), nullable=False, default=0.00, comment="Percentual do teto atingido (ex: 64.50%)")
    status_limite = Column(String(20), nullable=False, default="REGULAR", index=True, comment="REGULAR, ATENCAO, EXCESSO_LEVE, EXCESSO_GRAVE")

    cliente = relationship("Cliente", foreign_keys=[cliente_id])
    parametro_fiscal = relationship("MeiParametroFiscal", back_populates="controles")


class MeiMovimentacaoCaixa(TenantMixin, Base):
    """
    Lançamentos do Livro Caixa do MEI (entradas de receitas e saídas operacionais/retiradas).
    """
    __tablename__ = "mei_movimentacoes_caixa"
    __table_args__ = (
        Index("ix_mei_mov_cliente_data", "tenant_id", "cliente_id", "data_movimento"),
        {"comment": "Lançamentos e extrato do Livro Caixa de MEIs"}
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    data_movimento = Column(Date, nullable=False, index=True, comment="Data do lançamento financeiro")
    tipo = Column(String(10), nullable=False, index=True, comment="ENTRADA ou SAIDA")
    valor = Column(Numeric(12, 2), nullable=False, comment="Valor monetário positivo")
    origem_receita = Column(String(30), nullable=True, comment="COMERCIO_SEM_NF, COMERCIO_COM_NF, INDUSTRIA_SEM_NF, INDUSTRIA_COM_NF, SERVICO_SEM_NF, SERVICO_COM_NF")
    natureza_saida = Column(String(30), nullable=True, comment="DESPESA_OPERACIONAL, COMPRA_MERCADORIA, RETIRADA_TITULAR, TRIBUTO_DAS, OUTROS")
    descricao = Column(String(255), nullable=False, comment="Histórico da movimentação")
    categoria = Column(String(50), nullable=True, comment="Categoria gerencial (ex: Combustível, Aluguel)")
    numero_documento = Column(String(100), nullable=True, comment="Número de NF, recibo ou autenticação bancária")
    origem_registro = Column(String(20), nullable=False, default="MANUAL_ESCRITORIO", comment="MANUAL_ESCRITORIO, IMPORTACAO_OFX, IMPORTACAO_PDF, PORTAL_CLIENTE")
    conciliado = Column(Boolean, nullable=False, default=True, comment="Indica se a movimentação foi auditada e aprovada")

    cliente = relationship("Cliente", foreign_keys=[cliente_id])


class MeiRelatorioMensal(TenantMixin, Base):
    """
    Consolidação mensal oficial do Relatório das Receitas Brutas (Resolução CGSN nº 140/2018).
    """
    __tablename__ = "mei_relatorios_mensais"
    __table_args__ = (
        Index("ix_mei_rel_cliente_comp", "tenant_id", "cliente_id", "competencia", unique=True),
        {"comment": "Fechamento mensal oficial do Relatório de Receitas Brutas CGSN"}
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    competencia = Column(String(7), nullable=False, index=True, comment="Formato AAAA-MM (ex: 2026-10)")
    comercio_sem_nf = Column(Numeric(12, 2), nullable=False, default=0.00, comment="I - Revenda sem NF")
    comercio_com_nf = Column(Numeric(12, 2), nullable=False, default=0.00, comment="I - Revenda com NF")
    industria_sem_nf = Column(Numeric(12, 2), nullable=False, default=0.00, comment="II - Venda prod. industrializados sem NF")
    industria_com_nf = Column(Numeric(12, 2), nullable=False, default=0.00, comment="II - Venda prod. industrializados com NF")
    servico_sem_nf = Column(Numeric(12, 2), nullable=False, default=0.00, comment="III - Serviços sem NF")
    servico_com_nf = Column(Numeric(12, 2), nullable=False, default=0.00, comment="III - Serviços com NF")
    total_receita_bruta = Column(Numeric(12, 2), nullable=False, default=0.00, comment="Total da receita bruta no mês")
    total_despesas = Column(Numeric(12, 2), nullable=False, default=0.00, comment="Total de saídas no mês")
    lucro_apurado = Column(Numeric(12, 2), nullable=False, default=0.00, comment="Lucro apurado no mês")
    status = Column(String(20), nullable=False, default="RASCUNHO", comment="RASCUNHO, FECHADO, ASSINADO")
    data_fechamento = Column(Date, nullable=True, comment="Data de fechamento oficial")
    gerado_por = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)

    cliente = relationship("Cliente", foreign_keys=[cliente_id])


class MeiRegraClassificacao(TenantMixin, Base):
    """
    Regras de auto-aprendizado para auto-classificação inteligente de extratos bancários.
    """
    __tablename__ = "mei_regras_classificacao"
    __table_args__ = (
        Index("ix_mei_regras_busca", "tenant_id", "padrao_texto"),
        {"comment": "Regras de auto-classificação de extratos bancários de MEIs"}
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=True, index=True, comment="Cliente específico ou NULL para toda a base do escritório")
    padrao_texto = Column(String(100), nullable=False, index=True, comment="Texto-chave a buscar no histórico do extrato (ex: POSTO, TARIFA)")
    tipo = Column(String(10), nullable=False, comment="ENTRADA ou SAIDA")
    origem_receita = Column(String(30), nullable=True, comment="Classificação legal se for receita")
    natureza_saida = Column(String(30), nullable=True, comment="Classificação legal se for despesa")
    categoria = Column(String(50), nullable=True, comment="Categoria sugerida")
    prioridade = Column(Integer, nullable=False, default=10, comment="Ordem de precedência (maior = prioritário)")
    ativo = Column(Boolean, nullable=False, default=True, comment="Regra ativa ou inativa")

    cliente = relationship("Cliente", foreign_keys=[cliente_id])
