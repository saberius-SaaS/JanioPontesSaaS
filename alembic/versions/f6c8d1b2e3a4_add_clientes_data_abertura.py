"""Add clientes data_abertura

Revision ID: f6c8d1b2e3a4
Revises: 9a1bacd83088
Create Date: 2026-11-16 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f6c8d1b2e3a4'
down_revision: Union[str, Sequence[str], None] = '9a1bacd83088'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('clientes', sa.Column('data_abertura', sa.Date(), nullable=True, comment='Data oficial de abertura/registro do CNPJ na Receita Federal'))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('clientes', 'data_abertura')
