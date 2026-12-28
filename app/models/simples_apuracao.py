"""
Modelo SQLAlchemy para Apurações do Simples Nacional (PGDAS-D).
Armazena a prévia calculada/auditada pelo SaaS a partir dos dados do Domínio,
com RLS habilitada via TenantMixin.
"""
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.models.base import Base, TenantMixin, gerar_uuid

JSON_SIMPLES = JSON().with_variant(JSONB, "postgresql")


class ApuracaoSimplesNacional(TenantMixin, Base):
    """Prévia validada e histórico de auditoria do PGDAS-D por cliente e competência."""

    __tablename__ = "apuracoes_simples_nacional"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "cliente_id",
            "competencia",
            name="uq_apuracoes_simples_tenant_cliente_comp",
        ),
        {"comment": "Apurações e prévias validadas do PGDAS-D (Simples Nacional) com RLS"},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(
        UUID(as_uuid=True),
        ForeignKey("clientes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    competencia = Column(String(7), nullable=False, index=True, comment="Formato YYYY-MM")
    codi_emp = Column(String(20), nullable=True, index=True, comment="Código da empresa no Domínio")

    status = Column(
        String(30),
        nullable=False,
        default="PENDENTE_CALCULO",
        index=True,
        comment="PENDENTE_CALCULO | PRONTO | PENDENCIA | BLOQUEADO | LIBERADO_DOMINIO | TRANSMITIDA",
    )
    modo_execucao = Column(String(20), nullable=False, default="DRY_RUN", comment="DRY_RUN | SHADOW | PRODUCAO")

    receita_bruta_mes = Column(Numeric(15, 2), nullable=False, default=0)
    rbt12 = Column(Numeric(15, 2), nullable=False, default=0)
    folha_12m = Column(Numeric(15, 2), nullable=False, default=0)
    fator_r = Column(Numeric(8, 4), nullable=True)

    anexo_principal = Column(String(10), nullable=True, comment="I | II | III | IV | V")
    aliquota_nominal = Column(Numeric(8, 4), nullable=True)
    parcela_deduzir = Column(Numeric(15, 2), nullable=True)
    aliquota_efetiva = Column(Numeric(8, 4), nullable=True)

    das_calculado = Column(Numeric(15, 2), nullable=False, default=0)
    das_dominio = Column(Numeric(15, 2), nullable=True)
    diferenca_valor = Column(Numeric(15, 2), nullable=True)

    memoria_calculo_json = Column(JSON_SIMPLES, nullable=True)
    travas_auditoria_json = Column(JSON_SIMPLES, nullable=True)
    bloqueado_motivo = Column(Text, nullable=True)

    aprovado_em = Column(DateTime(timezone=True), nullable=True)
    aprovado_por_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    numero_recibo_pgdas = Column(String(80), nullable=True)
    liberado_para_dominio = Column(Boolean, nullable=False, default=False)
