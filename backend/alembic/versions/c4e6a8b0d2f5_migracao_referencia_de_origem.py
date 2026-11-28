"""migracao: referencia de origem dos registros importados de outro sistema

Revision ID: c4e6a8b0d2f5
Revises: b3d5f7a9c1e4
Create Date: 2026-11-28 21:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c4e6a8b0d2f5'
down_revision: Union[str, Sequence[str], None] = 'b3d5f7a9c1e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'mig_referencia',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('entidade', sa.String(length=20), nullable=False),
        sa.Column('chave', sa.String(length=160), nullable=False),
        sa.Column('registro_id', sa.Integer(), nullable=False),
        sa.Column('dados', sa.JSON(), nullable=True),
        sa.Column('criado_em', sa.DateTime(timezone=True), nullable=False),
        sa.Column('atualizado_em', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenant.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'entidade', 'chave', name='uq_mig_referencia'),
    )
    with op.batch_alter_table('mig_referencia', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_mig_referencia_tenant_id'), ['tenant_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('mig_referencia', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_mig_referencia_tenant_id'))
    op.drop_table('mig_referencia')
