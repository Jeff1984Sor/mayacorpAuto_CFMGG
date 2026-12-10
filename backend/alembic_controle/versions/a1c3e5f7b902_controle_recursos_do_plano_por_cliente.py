"""controle: recursos do plano valendo de verdade, com exceções por cliente

Revision ID: a1c3e5f7b902
Revises: d8f1b3a5c279
Create Date: 2026-12-10 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a1c3e5f7b902'
down_revision: Union[str, Sequence[str], None] = 'd8f1b3a5c279'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('cliente', schema=None) as batch_op:
        batch_op.add_column(sa.Column('recursos_todos', sa.Boolean(), server_default=sa.false(), nullable=False))
        batch_op.add_column(sa.Column('recursos_extras', sa.JSON(), server_default='[]', nullable=False))
        batch_op.add_column(sa.Column('recursos_retirados', sa.JSON(), server_default='[]', nullable=False))
    # ninguém perde nada ao ligar: quem já existe fica com tudo liberado até a MayaCorp ajustar na ficha.
    # Cliente novo nasce com a coluna desligada e segue o plano.
    op.execute(sa.text("UPDATE cliente SET recursos_todos = :sim").bindparams(sim=True))


def downgrade() -> None:
    with op.batch_alter_table('cliente', schema=None) as batch_op:
        batch_op.drop_column('recursos_retirados')
        batch_op.drop_column('recursos_extras')
        batch_op.drop_column('recursos_todos')
