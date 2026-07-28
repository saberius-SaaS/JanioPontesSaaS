"""Add TicketJustificativa e isento_penalidade

Revision ID: 40b8c3e50752
Revises: e59b8f62bfd0
Create Date: 2026-07-28 10:36:19.056557

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '40b8c3e50752'
down_revision: Union[str, Sequence[str], None] = 'e59b8f62bfd0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('tickets_justificativa',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('id_controle_tarefa', sa.String(length=50), nullable=False, comment='Referência ao id_controle da Tarefa'),
    sa.Column('solicitante_id', sa.UUID(), nullable=True, comment='Usuário que enviou a justificativa'),
    sa.Column('justificativa_texto', sa.Text(), nullable=False, comment='Explicação do atraso informada pelo usuário'),
    sa.Column('arquivos_evidencia', sa.Text(), nullable=True, comment='URLs dos comprovantes separados por pipe (|)'),
    sa.Column('status', sa.String(length=20), nullable=False, comment='PENDENTE, APROVADO, REJEITADO'),
    sa.Column('avaliador_id', sa.UUID(), nullable=True, comment='Admin que avaliou o ticket'),
    sa.Column('data_avaliacao', sa.DateTime(timezone=True), nullable=True, comment='Data e hora da avaliação'),
    sa.Column('motivo_decisao', sa.Text(), nullable=True, comment='Notas do admin ao aprovar ou rejeitar'),
    sa.Column('criado_em', sa.DateTime(timezone=True), nullable=False, comment='Data de criação do registro'),
    sa.Column('atualizado_em', sa.DateTime(timezone=True), nullable=False, comment='Data da última atualização'),
    sa.Column('tenant_id', sa.UUID(), nullable=False, comment='ID do escritório proprietário (RLS)'),
    sa.ForeignKeyConstraint(['avaliador_id'], ['usuarios.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['solicitante_id'], ['usuarios.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    comment='Tickets de validação de atrasos para isenção de penalidades'
    )
    op.create_index(op.f('ix_tickets_justificativa_id_controle_tarefa'), 'tickets_justificativa', ['id_controle_tarefa'], unique=False)
    op.create_index(op.f('ix_tickets_justificativa_status'), 'tickets_justificativa', ['status'], unique=False)
    op.create_index(op.f('ix_tickets_justificativa_tenant_id'), 'tickets_justificativa', ['tenant_id'], unique=False)
    op.add_column('historico_tarefas', sa.Column('isento_penalidade', sa.Boolean(), nullable=True, comment='Isento de penalidade por justificativa'))
    op.add_column('tarefas', sa.Column('isento_penalidade', sa.Boolean(), nullable=True, comment='Isento de penalidade por justificativa'))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('tarefas', 'isento_penalidade')
    op.drop_column('historico_tarefas', 'isento_penalidade')
    op.drop_index(op.f('ix_tickets_justificativa_tenant_id'), table_name='tickets_justificativa')
    op.drop_index(op.f('ix_tickets_justificativa_status'), table_name='tickets_justificativa')
    op.drop_index(op.f('ix_tickets_justificativa_id_controle_tarefa'), table_name='tickets_justificativa')
    op.drop_table('tickets_justificativa')

