"""add_cliente_id_fk

Revision ID: bd0c1443cc4b
Revises: 21ec347e86bf
Create Date: 2026-07-22 18:59:43.537417

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'bd0c1443cc4b'
down_revision: Union[str, Sequence[str], None] = '21ec347e86bf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Adicionar colunas nullable
    tables = [
        "tarefas",
        "protocolos",
        "historico_tarefas",
        "solicitacoes",
        "balancetes_analise",
        "sessoes_chat_cfo"
    ]
    
    for table in tables:
        op.add_column(
            table,
            sa.Column("cliente_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True)
        )
    
    # 2. Executar Backfill
    for table in tables:
        op.execute(
            f"""
            UPDATE {table} t
            SET cliente_id = c.id
            FROM clientes c
            WHERE t.cliente = c.cliente AND t.tenant_id = c.tenant_id
            """
        )
        
    # 3. Criar índices
    for table in tables:
        op.create_index(
            op.f(f"ix_{table}_cliente_id"),
            table,
            ["cliente_id"],
            unique=False
        )


def downgrade() -> None:
    tables = [
        "tarefas",
        "protocolos",
        "historico_tarefas",
        "solicitacoes",
        "balancetes_analise",
        "sessoes_chat_cfo"
    ]
    
    for table in tables:
        op.drop_index(op.f(f"ix_{table}_cliente_id"), table_name=table)
        op.drop_column(table, "cliente_id")

