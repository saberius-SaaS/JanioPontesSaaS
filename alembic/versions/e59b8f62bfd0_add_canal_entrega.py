"""add_canal_entrega

Revision ID: e59b8f62bfd0
Revises: 2f16afc1b82b
Create Date: 2026-07-27 14:56:18.430642

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e59b8f62bfd0'
down_revision: Union[str, Sequence[str], None] = '2f16afc1b82b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('clientes', sa.Column('canal_entrega', sa.String(length=20), nullable=True, comment='Canal de entrega: EMAIL, WHATSAPP, AMBOS'))


def downgrade() -> None:
    op.drop_column('clientes', 'canal_entrega')
