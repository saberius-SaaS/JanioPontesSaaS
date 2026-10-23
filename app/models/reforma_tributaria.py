"""
Modelo SQLAlchemy: Reforma Tributária (EC 132/2023 - IBS, CBS e IS)
Persistência progressiva (Dossiê Contínuo) e Snapshots Históricos Versionados com RLS.
"""
from sqlalchemy import Column, Integer, String, Text, Boolean, Numeric, DateTime, ForeignKey, JSON
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship, backref

from app.models.base import Base, TenantMixin, gerar_uuid

# Usa JSONB no PostgreSQL (produção) e JSON no SQLite (testes automatizados rápidos)
JSON_TRIBUTARIO = JSON().with_variant(JSONB, "postgresql")


class ParametrosReforma(TenantMixin, Base):
    """
    Parâmetros e alíquotas legais de referência da Reforma Tributária.
    Configuráveis por tenant (escritório) conforme regulamentações de Leis Complementares.
    """
    __tablename__ = "parametros_reforma_tributaria"
    __table_args__ = {"comment": "Parâmetros e alíquotas legais da Reforma Tributária (EC 132/2023)"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    ano_vigencia = Column(Integer, default=2026, nullable=False, comment="Ano de início/base da parametrização")
    
    # Alíquotas de Referência Padrão
    aliquota_cbs = Column(Numeric(5, 2), default=8.80, nullable=False, comment="Alíquota CBS Federal padrão (%)")
    aliquota_ibs = Column(Numeric(5, 2), default=17.70, nullable=False, comment="Alíquota IBS Estadual/Municipal padrão (%)")
    aliquota_total_padrao = Column(Numeric(5, 2), default=26.50, nullable=False, comment="Alíquota total padrão somada (%)")
    
    # Faixas de Sensibilidade
    aliquota_otimista = Column(Numeric(5, 2), default=25.50, nullable=False, comment="Cenário otimista com teto (%)")
    aliquota_estressada = Column(Numeric(5, 2), default=28.00, nullable=False, comment="Cenário conservador/estressado (%)")
    
    # Redutores Constitucionais
    reducao_saude_educacao = Column(Numeric(5, 2), default=60.00, nullable=False, comment="Redução de alíquota para Saúde e Educação (%)")
    reducao_profissoes_regulamentadas = Column(Numeric(5, 2), default=30.00, nullable=False, comment="Redução para profissões regulamentadas (%)")
    
    # Cronograma e regras adicionais em JSON (PostgreSQL JSONB / SQLite JSON)
    cronograma_transicao = Column(JSON_TRIBUTARIO, nullable=True, comment="Pesos de transição ano a ano 2026-2033")
    regras_setoriais = Column(JSON_TRIBUTARIO, nullable=True, comment="Configurações setoriais específicas (IS, monofásicos, etc.)")
    atualizado_por = Column(String(255), nullable=True, comment="Identificação de quem atualizou os parâmetros")


class ClienteDossieReforma(TenantMixin, Base):
    """
    Dossiê Permanente do Cliente: Estado atual vivo e contínuo.
    Permite que qualquer usuário retome o trabalho sem redigitar dados e anexando novos relatórios.
    """
    __tablename__ = "clientes_dossies_reforma"
    __table_args__ = {"comment": "Dossiê contínuo de dados fiscais da Reforma Tributária por cliente"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(
        UUID(as_uuid=True),
        ForeignKey("clientes.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
        comment="Cliente associado ao dossiê"
    )

    regime_apurado = Column(String(50), nullable=True, comment="SIMPLES, LUCRO PRESUMIDO, LUCRO REAL")
    setor_atuacao = Column(String(100), nullable=True, comment="SAUDE, EDUCACAO, PROFISSAO_REGULAMENTADA, SERVICOS_GERAIS, COMERCIO, INDUSTRIA, IMOBILIARIO")
    cnae_principal = Column(String(20), nullable=True, comment="CNAE principal ou de maior faturamento")
    competencia_base = Column(String(50), nullable=True, default="LTM - Últimos 12 Meses", comment="Competência base dos dados informados")

    # Macronúmeros Financeiros
    faturamento_anual_total = Column(Numeric(15, 2), default=0.00, nullable=False, comment="Faturamento bruto acumulado")
    faturamento_servicos = Column(Numeric(15, 2), default=0.00, nullable=False, comment="Faturamento com serviços sujeitos a ISS")
    faturamento_produtos = Column(Numeric(15, 2), default=0.00, nullable=False, comment="Faturamento com mercadorias/vendas sujeitas a ICMS/IPI")
    
    # Mix de Mercado (B2B vs B2C)
    percentual_b2b = Column(Numeric(5, 2), default=50.00, nullable=False, comment="% Vendas para Empresas (Lucro Real/Presumido)")
    percentual_b2c = Column(Numeric(5, 2), default=50.00, nullable=False, comment="% Vendas para Consumidor Final ou Simples")

    # Obtenção de Créditos
    compras_insumos_com_credito = Column(Numeric(15, 2), default=0.00, nullable=False, comment="Total anual de despesas/insumos que geram crédito")
    despesas_folha_salarios = Column(Numeric(15, 2), default=0.00, nullable=False, comment="Total anual de salários, pró-labore e encargos (sem crédito)")
    percentual_compras_simples = Column(Numeric(5, 2), default=30.00, nullable=False, comment="% Compras de fornecedores do Simples Nacional")
    percentual_compras_mei_sem_credito = Column(Numeric(5, 2), default=0.00, nullable=False, comment="% Compras/Serviços de MEI ou Terceiros sem crédito")

    # Alíquotas Atuais de Referência
    aliquota_iss_atual = Column(Numeric(5, 2), default=5.00, nullable=False, comment="Alíquota média de ISS atual (%)")
    aliquota_icms_media_atual = Column(Numeric(5, 2), default=18.00, nullable=False, comment="Alíquota média de ICMS atual (%)")

    # Metadados e Relatórios Anexados
    dados_complementares = Column(JSON_TRIBUTARIO, nullable=True, comment="Outros parâmetros detalhados (ex.: PIS/COFINS atual, anexo do Simples)")
    relatorios_anexados = Column(JSON_TRIBUTARIO, nullable=True, comment="Arquivos auxiliares vinculados (Domínio, Jettax, A10)")
    atualizado_por = Column(String(255), nullable=True, comment="Usuário que atualizou por último")

    cliente = relationship("Cliente", backref=backref("dossie_reforma", uselist=False, cascade="all, delete-orphan"))


class SimulacaoReforma(TenantMixin, Base):
    """
    Snapshots Históricos Versionados: Diagnósticos formais congelados no tempo.
    Garante incontestabilidade jurídica, rastreabilidade e comparabilidade histórica.
    """
    __tablename__ = "simulacoes_reforma_tributaria"
    __table_args__ = {"comment": "Snapshots imutáveis de diagnósticos da Reforma Tributária"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(
        UUID(as_uuid=True),
        ForeignKey("clientes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Cliente avaliado"
    )
    dossie_id = Column(
        UUID(as_uuid=True),
        ForeignKey("clientes_dossies_reforma.id", ondelete="SET NULL"),
        nullable=True,
        comment="Dossiê de origem que gerou o snapshot"
    )

    versao = Column(Integer, default=1, nullable=False, comment="Número sequencial da versão (1, 2, 3...)")
    titulo = Column(String(255), nullable=False, default="Diagnóstico Reforma Tributária", comment="Título da análise")
    regime_apurado = Column(String(50), nullable=False, comment="SIMPLES, LUCRO PRESUMIDO, LUCRO REAL")
    cenario_aplicado = Column(String(50), default="BASE", nullable=False, comment="BASE, OTIMISTA, ESTRESSADO")

    # Cópias fiéis e imutáveis dos resultados
    dados_entrada_snapshot = Column(JSON_TRIBUTARIO, nullable=False, comment="Cópia exata dos dados financeiros utilizados no cálculo")
    resultado_consolidado = Column(JSON_TRIBUTARIO, nullable=False, comment="Carga atual vs futura, variações em R$ e % de margem")
    cronograma_transicao = Column(JSON_TRIBUTARIO, nullable=False, comment="Evolução anual 2026-2033")
    memoria_calculo = Column(JSON_TRIBUTARIO, nullable=False, comment="Memorial auditável passo a passo com embasamento legal")
    indicadores_credito = Column(JSON_TRIBUTARIO, nullable=True, comment="Termômetro de folha, break-even e mix de fornecedores")
    decisao_simples = Column(JSON_TRIBUTARIO, nullable=True, comment="Análise e recomendação Tradicional vs Misto")

    # Governança e Aprovação
    status_aprovacao = Column(String(30), default="RASCUNHO", nullable=False, comment="RASCUNHO, AGUARDANDO_REVISAO, HOMOLOGADO_ADMIN")
    homologado_por = Column(String(255), nullable=True, comment="Nome e identificação do responsável técnico que homologou")
    homologado_em = Column(DateTime(timezone=True), nullable=True, comment="Data/hora da homologação técnica")

    # Entrega ao Cliente
    liberado_portal_cliente = Column(Boolean, default=False, nullable=False, comment="Se o cliente final pode visualizar no Portal")
    pdf_path = Column(String(500), nullable=True, comment="Caminho do PDF gerado no GCS/Storage")
    observacoes_internas = Column(Text, nullable=True, comment="Anotações do analista/contador")
    criado_por = Column(String(255), nullable=True, comment="Usuário que gerou o snapshot")

    cliente = relationship(
        "Cliente",
        backref=backref(
            "simulacoes_reforma",
            cascade="all, delete-orphan",
            order_by="desc(SimulacaoReforma.versao)"
        )
    )
