"""controle: mensalidade cobrada pelo Faturamento (o plano não gera cobrança; vale a regra recorrente)

Revision ID: b3d5f7a9c124
Revises: a1c3e5f7b902
Create Date: 2026-12-10 14:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = 'b3d5f7a9c124'
down_revision: str | Sequence[str] | None = 'a1c3e5f7b902'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('cliente', schema=None) as batch_op:
        batch_op.add_column(sa.Column('mensalidade_pelo_faturamento', sa.Boolean(), server_default=sa.false(),
                                      nullable=False))


def downgrade() -> None:
    with op.batch_alter_table('cliente', schema=None) as batch_op:
        batch_op.drop_column('mensalidade_pelo_faturamento')
