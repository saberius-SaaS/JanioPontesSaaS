"""Add notas_validacao to tarefas and historico_tarefas

Revision ID: a1b2c3d4e5f6
Revises: f5c94f97d378
Create Date: 2026-07-20 08:58:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = 'f5c94f97d378'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add notas_validacao column to tarefas and historico_tarefas."""
    op.add_column('tarefas', sa.Column('notas_validacao', sa.Text(), nullable=True,
                  comment='Anotações do admin na aprovação/rejeição'))
    op.add_column('historico_tarefas', sa.Column('notas_validacao', sa.Text(), nullable=True,
                  comment='Anotações do admin na aprovação/rejeição'))


def downgrade() -> None:
    """Remove notas_validacao column."""
    op.drop_column('historico_tarefas', 'notas_validacao')
    op.drop_column('tarefas', 'notas_validacao')
