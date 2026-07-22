"""add_cliente_id_constraints

Revision ID: 2f16afc1b82b
Revises: bd0c1443cc4b
Create Date: 2026-07-22 19:09:27.199665

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2f16afc1b82b'
down_revision: Union[str, Sequence[str], None] = 'bd0c1443cc4b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Adicionar Foreign Keys
    op.create_foreign_key(
        "fk_tarefas_cliente_id",
        "tarefas", "clientes",
        ["cliente_id"], ["id"],
        ondelete="CASCADE"
    )
    op.create_foreign_key(
        "fk_protocolos_cliente_id",
        "protocolos", "clientes",
        ["cliente_id"], ["id"],
        ondelete="SET NULL"
    )
    op.create_foreign_key(
        "fk_historico_tarefas_cliente_id",
        "historico_tarefas", "clientes",
        ["cliente_id"], ["id"],
        ondelete="SET NULL"
    )
    op.create_foreign_key(
        "fk_solicitacoes_cliente_id",
        "solicitacoes", "clientes",
        ["cliente_id"], ["id"],
        ondelete="CASCADE"
    )
    op.create_foreign_key(
        "fk_balancetes_analise_cliente_id",
        "balancetes_analise", "clientes",
        ["cliente_id"], ["id"],
        ondelete="CASCADE"
    )
    op.create_foreign_key(
        "fk_sessoes_chat_cfo_cliente_id",
        "sessoes_chat_cfo", "clientes",
        ["cliente_id"], ["id"],
        ondelete="CASCADE"
    )


def downgrade() -> None:
    op.drop_constraint("fk_tarefas_cliente_id", "tarefas", type_="foreignkey")
    op.drop_constraint("fk_protocolos_cliente_id", "protocolos", type_="foreignkey")
    op.drop_constraint("fk_historico_tarefas_cliente_id", "historico_tarefas", type_="foreignkey")
    op.drop_constraint("fk_solicitacoes_cliente_id", "solicitacoes", type_="foreignkey")
    op.drop_constraint("fk_balancetes_analise_cliente_id", "balancetes_analise", type_="foreignkey")
    op.drop_constraint("fk_sessoes_chat_cfo_cliente_id", "sessoes_chat_cfo", type_="foreignkey")
