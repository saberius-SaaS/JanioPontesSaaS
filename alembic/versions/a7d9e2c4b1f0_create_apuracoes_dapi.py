"""Create apuracoes_dapi table

Revision ID: a7d9e2c4b1f0
Revises: f6c8d1b2e3a4
Create Date: 2026-12-29 10:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "a7d9e2c4b1f0"
down_revision: Union[str, Sequence[str], None] = "f6c8d1b2e3a4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create apuracoes_dapi table if it does not exist."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("apuracoes_dapi"):
        return

    op.create_table(
        "apuracoes_dapi",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "cliente_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("clientes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("competencia", sa.String(length=7), nullable=False, comment="Formato YYYY-MM"),
        sa.Column("codi_emp", sa.String(length=20), nullable=True, comment="Código da empresa no Domínio"),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
            server_default="PRONTO",
            comment="PRONTO | PENDENCIA | LIBERADO_DOMINIO | TRANSMITIDA",
        ),
        sa.Column(
            "liberado_para_dominio",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("aprovado_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "aprovado_por_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("usuarios.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "cliente_id",
            "competencia",
            name="uq_apuracoes_dapi_tenant_cliente_comp",
        ),
        comment="Aprovações e liberações da DAPI (ICMS-MG) com RLS",
    )
    op.create_index("ix_apuracoes_dapi_tenant_id", "apuracoes_dapi", ["tenant_id"])
    op.create_index("ix_apuracoes_dapi_cliente_id", "apuracoes_dapi", ["cliente_id"])
    op.create_index("ix_apuracoes_dapi_competencia", "apuracoes_dapi", ["competencia"])
    op.create_index("ix_apuracoes_dapi_codi_emp", "apuracoes_dapi", ["codi_emp"])
    op.create_index("ix_apuracoes_dapi_status", "apuracoes_dapi", ["status"])


def downgrade() -> None:
    """Drop apuracoes_dapi table if it exists."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("apuracoes_dapi"):
        return
    op.drop_table("apuracoes_dapi")
