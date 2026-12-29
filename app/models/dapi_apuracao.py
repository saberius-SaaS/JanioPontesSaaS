"""
Modelo SQLAlchemy para Aprovação/Liberação da DAPI (ICMS-MG).
Armazena o status de liberação para transmissão no Domínio por cliente e competência,
com RLS habilitada via TenantMixin.
"""
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import Base, TenantMixin, gerar_uuid


class ApuracaoDapi(TenantMixin, Base):
    """Registro de aprovação e liberação da DAPI (ICMS-MG) por cliente e competência."""

    __tablename__ = "apuracoes_dapi"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "cliente_id",
            "competencia",
            name="uq_apuracoes_dapi_tenant_cliente_comp",
        ),
        {"comment": "Aprovações e liberações da DAPI (ICMS-MG) com RLS"},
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
        default="PRONTO",
        index=True,
        comment="PRONTO | PENDENCIA | LIBERADO_DOMINIO | TRANSMITIDA",
    )
    liberado_para_dominio = Column(Boolean, nullable=False, default=False)
    aprovado_em = Column(DateTime(timezone=True), nullable=True)
    aprovado_por_id = Column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="SET NULL"),
        nullable=True,
    )
