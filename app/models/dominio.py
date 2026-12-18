"""
Modelos SQLAlchemy da Integração Janio Pontes SaaS <-> Domínio Sistemas (Sybase SQL Anywhere).
Todas as tabelas operam com TenantMixin (tenant_id + timestamps) e RLS em produção.
"""
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.models.base import Base, TenantMixin, gerar_uuid

JSON_DOMINIO = JSON().with_variant(JSONB, "postgresql")


class DominioAgente(TenantMixin, Base):
    """Registro e telemetria do JP Domínio Sync Agent instalado no servidor local."""

    __tablename__ = "dominio_agentes"
    __table_args__ = {"comment": "Agentes locais de sincronização Domínio (RLS)"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    nome = Column(String(100), nullable=False, comment="Nome identificador do agente")
    hostname = Column(String(120), nullable=True, comment="Hostname do Windows Server")
    versao_agente = Column(String(30), nullable=True)
    versao_sybase = Column(String(60), nullable=True)
    secret_id = Column(String(120), nullable=True, comment="Nome do segredo HMAC no Secret Manager")
    hmac_secret_hash = Column(String(128), nullable=True, comment="Hash SHA-256 da chave HMAC para referência")
    status = Column(String(20), nullable=False, default="OFFLINE", index=True)
    status_sybase = Column(String(20), nullable=True)
    latencia_ms = Column(Integer, nullable=True)
    ultimo_seq_audados = Column(BigInteger, nullable=False, default=0)
    fila_spooler = Column(Integer, nullable=False, default=0)
    ultimo_heartbeat_em = Column(DateTime(timezone=True), nullable=True)
    metadados_json = Column(JSON_DOMINIO, nullable=True)


class DominioComando(TenantMixin, Base):
    """Fila de comandos tipados entregues ao agente via Command Polling no heartbeat."""

    __tablename__ = "dominio_comandos"
    __table_args__ = {"comment": "Comandos enfileirados para o agente Domínio (RLS)"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    agente_id = Column(UUID(as_uuid=True), ForeignKey("dominio_agentes.id", ondelete="CASCADE"), nullable=False, index=True)
    comando = Column(String(50), nullable=False, comment="Allowlist: SYNC_CADASTRO, SYNC_COMPETENCIA, etc.")
    parametros_json = Column(JSON_DOMINIO, nullable=True)
    status = Column(String(20), nullable=False, default="PENDENTE", index=True)
    solicitado_por = Column(String(120), nullable=True)
    entregue_em = Column(DateTime(timezone=True), nullable=True)
    concluido_em = Column(DateTime(timezone=True), nullable=True)
    resultado_json = Column(JSON_DOMINIO, nullable=True)
    erro_mensagem = Column(Text, nullable=True)


class DominioSyncLote(TenantMixin, Base):
    """Staging transacional e log idempotente de lotes ingeridos (SKIP LOCKED)."""

    __tablename__ = "dominio_sync_lotes"
    __table_args__ = (
        UniqueConstraint("tenant_id", "batch_uuid", name="uq_dominio_sync_lotes_tenant_batch"),
        {"comment": "Lotes de ingestão idempotente do agente Domínio (RLS)"},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    agente_id = Column(UUID(as_uuid=True), ForeignKey("dominio_agentes.id", ondelete="SET NULL"), nullable=True, index=True)
    batch_uuid = Column(UUID(as_uuid=True), nullable=False, index=True)
    query_id = Column(String(60), nullable=False, index=True)
    competencia = Column(String(10), nullable=True, index=True)
    particao_hash = Column(String(64), nullable=True)
    qtd_registros = Column(Integer, nullable=False, default=0)
    payload_json = Column(JSON_DOMINIO, nullable=True)
    status = Column(String(20), nullable=False, default="PENDENTE", index=True)
    tempo_ms = Column(Integer, nullable=True)
    erro = Column(Text, nullable=True)
    processado_em = Column(DateTime(timezone=True), nullable=True)


class DominioEmpresaVinculo(TenantMixin, Base):
    """Vínculo relacional entre cliente SaaS e codi_emp no Domínio validado por CNPJ."""

    __tablename__ = "dominio_empresas_vinculo"
    __table_args__ = (
        UniqueConstraint("tenant_id", "codi_emp", name="uq_dominio_vinculo_tenant_codi_emp"),
        {"comment": "Mapeamento cliente_id <-> codi_emp Domínio (RLS)"},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    cliente_obj = relationship("Cliente", foreign_keys=[cliente_id])
    codi_emp = Column(Integer, nullable=False, index=True)
    cnpj = Column(String(20), nullable=False, index=True)
    razao_social_dominio = Column(String(255), nullable=True)
    situacao_dominio = Column(String(20), nullable=True)
    regime_dominio = Column(String(50), nullable=True)
    modulos_ativos_json = Column(JSON_DOMINIO, nullable=True)
    bloquear_sobrescrita_manual = Column(Boolean, nullable=False, default=False)
    piloto_obrigacoes_ativo = Column(Boolean, nullable=False, default=False)
    ultimo_sync_em = Column(DateTime(timezone=True), nullable=True)


class DominioFiscalResumoTributario(TenantMixin, Base):
    """Camada analítica fiscal compacta agregada por operação, CFOP, CST e NCM."""

    __tablename__ = "dominio_fiscal_resumo_tributario"
    __table_args__ = {"comment": "Resumo tributário fiscal agregado do Domínio (RLS)"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    codi_emp = Column(Integer, nullable=False, index=True)
    competencia = Column(String(10), nullable=False, index=True)
    tipo_op = Column(String(20), nullable=False)
    modelo_doc = Column(String(10), nullable=True)
    cfop = Column(String(10), nullable=True)
    cst_csosn = Column(String(10), nullable=True)
    ncm = Column(String(16), nullable=True)
    aliquota = Column(Numeric(6, 2), nullable=True)
    qtd_docs = Column(Integer, nullable=False, default=0)
    valor_contabil = Column(Numeric(15, 2), nullable=False, default=0)
    base_calculo = Column(Numeric(15, 2), nullable=False, default=0)
    valor_icms = Column(Numeric(15, 2), nullable=False, default=0)
    valor_icms_st = Column(Numeric(15, 2), nullable=False, default=0)
    valor_ipi = Column(Numeric(15, 2), nullable=False, default=0)
    valor_pis = Column(Numeric(15, 2), nullable=False, default=0)
    valor_cofins = Column(Numeric(15, 2), nullable=False, default=0)
    valor_iss = Column(Numeric(15, 2), nullable=False, default=0)
    retencoes = Column(Numeric(15, 2), nullable=False, default=0)


class DominioApuracaoFiscal(TenantMixin, Base):
    """Apurações e saldos de guias fiscais do Domínio por tributo e competência."""

    __tablename__ = "dominio_apuracoes_fiscais"
    __table_args__ = {"comment": "Apurações fiscais do Domínio por tributo (RLS)"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    codi_emp = Column(Integer, nullable=False, index=True)
    competencia = Column(String(10), nullable=False, index=True)
    tributo = Column(String(30), nullable=False)
    codigo_receita = Column(String(20), nullable=True)
    valor_apurado = Column(Numeric(15, 2), nullable=False, default=0)
    vencimento = Column(Date, nullable=True)
    status_fechamento = Column(String(30), nullable=True)
    particao_hash = Column(String(64), nullable=True)


class DominioFolhaResumo(TenantMixin, Base):
    """Indicadores mensais agregados de folha sem PII nominal."""

    __tablename__ = "dominio_folha_resumo"
    __table_args__ = {"comment": "Indicadores agregados de folha do Domínio (RLS)"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    codi_emp = Column(Integer, nullable=False, index=True)
    competencia = Column(String(10), nullable=False, index=True)
    qtd_ativos = Column(Integer, nullable=False, default=0)
    qtd_admissoes = Column(Integer, nullable=False, default=0)
    qtd_rescisoes = Column(Integer, nullable=False, default=0)
    qtd_ferias = Column(Integer, nullable=False, default=0)
    possui_prolabore = Column(Boolean, nullable=False, default=False)
    total_proventos = Column(Numeric(15, 2), nullable=False, default=0)
    base_inss = Column(Numeric(15, 2), nullable=False, default=0)
    valor_inss = Column(Numeric(15, 2), nullable=False, default=0)
    base_fgts = Column(Numeric(15, 2), nullable=False, default=0)
    valor_fgts = Column(Numeric(15, 2), nullable=False, default=0)


class DominioContabilSaldo(TenantMixin, Base):
    """Saldos contábeis estruturados por conta analítica e competência."""

    __tablename__ = "dominio_contabil_saldos"
    __table_args__ = {"comment": "Saldos contábeis estruturados do Domínio (RLS)"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    codi_emp = Column(Integer, nullable=False, index=True)
    competencia = Column(String(10), nullable=False, index=True)
    codigo_conta = Column(String(40), nullable=False)
    classificacao = Column(String(60), nullable=True)
    nome_conta = Column(String(160), nullable=True)
    grupo_canonico = Column(String(40), nullable=True)
    saldo_anterior = Column(Numeric(15, 2), nullable=False, default=0)
    debitos = Column(Numeric(15, 2), nullable=False, default=0)
    creditos = Column(Numeric(15, 2), nullable=False, default=0)
    saldo_atual = Column(Numeric(15, 2), nullable=False, default=0)


class DominioAuditAchado(TenantMixin, Base):
    """Divergências detectadas pelo Motor de Auditoria Preventiva."""

    __tablename__ = "dominio_audit_achados"
    __table_args__ = {"comment": "Achados de auditoria preventiva Domínio (RLS)"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    regra_codigo = Column(String(60), nullable=False, index=True)
    severidade = Column(String(20), nullable=False, default="MEDIO")
    competencia = Column(String(10), nullable=False, index=True)
    impacto_financeiro_estimado = Column(Numeric(15, 2), nullable=False, default=0)
    explicacao_tecnica_json = Column(JSON_DOMINIO, nullable=True)
    evidencia_docs_json = Column(JSON_DOMINIO, nullable=True)
    status = Column(String(30), nullable=False, default="ABERTO", index=True)
    tarefa_id = Column(UUID(as_uuid=True), ForeignKey("tarefas.id", ondelete="SET NULL"), nullable=True, index=True)


class DominioAuditSilenciamento(TenantMixin, Base):
    """Whitelist auditável de falsos positivos homologados."""

    __tablename__ = "dominio_audit_silenciamentos"
    __table_args__ = {"comment": "Silenciamentos de regras de auditoria Domínio (RLS)"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    regra_codigo = Column(String(60), nullable=False, index=True)
    motivo = Column(Text, nullable=False)
    valido_ate = Column(Date, nullable=True)
    aprovado_por = Column(String(120), nullable=False)


class DominioFiscalDocumento(TenantMixin, Base):
    """Detalhamento nota a nota (Q09) para evidências de auditoria fiscal."""

    __tablename__ = "dominio_fiscal_documentos"
    __table_args__ = {"comment": "Documentos fiscais detalhados do Domínio (RLS)"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    codi_emp = Column(Integer, nullable=False, index=True)
    competencia = Column(String(10), nullable=False, index=True)
    tipo_op = Column(String(12), nullable=False, default="SAIDA")
    codi_doc = Column(Integer, nullable=True)
    numero_nf = Column(String(30), nullable=True)
    serie = Column(String(10), nullable=True)
    modelo_doc = Column(String(20), nullable=True)
    data_emissao = Column(String(20), nullable=True)
    chave_nfe = Column(String(60), nullable=True)
    cancelada = Column(String(5), nullable=True)
    cnpj_participante = Column(String(20), nullable=True)
    nome_participante = Column(String(160), nullable=True)
    uf = Column(String(4), nullable=True)
    cfop = Column(String(10), nullable=True, index=True)
    cst_csosn = Column(String(10), nullable=True, index=True)
    ncm = Column(String(16), nullable=True)
    valor_contabil = Column(Numeric(15, 2), nullable=False, default=0)
    base_calculo = Column(Numeric(15, 2), nullable=False, default=0)
    valor_icms = Column(Numeric(15, 2), nullable=False, default=0)


class DominioFiscalProdutoST(TenantMixin, Base):
    """Movimentação agregada por produto (Q13) para auditoria Entrada × Saída de ICMS-ST."""

    __tablename__ = "dominio_fiscal_produtos_st"
    __table_args__ = {"comment": "Produtos fiscais para auditoria de ICMS-ST (RLS)"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True)
    codi_emp = Column(Integer, nullable=False, index=True)
    competencia = Column(String(10), nullable=False, index=True)
    tipo_op = Column(String(12), nullable=False, index=True)  # ENTRADA | SAIDA
    codigo_produto = Column(String(60), nullable=False, index=True)
    descricao_produto = Column(String(200), nullable=True)
    ncm = Column(String(16), nullable=True)
    cfop = Column(String(10), nullable=True)
    cst_csosn = Column(String(10), nullable=True)
    qtd_docs = Column(Integer, nullable=False, default=0)
    quantidade = Column(Numeric(15, 4), nullable=False, default=0)
    valor_contabil = Column(Numeric(15, 2), nullable=False, default=0)
    valor_icms = Column(Numeric(15, 2), nullable=False, default=0)
    valor_icms_st = Column(Numeric(15, 2), nullable=False, default=0)
    ultima_movimentacao = Column(String(20), nullable=True)
