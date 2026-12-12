"""valor de referência (R$/hora) na categoria do profissional; vazio nas que já existem

Revision ID: f1a2c3d4e506
Revises: e7c9a1b3d405
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f1a2c3d4e506"
down_revision: str | Sequence[str] | None = "e7c9a1b3d405"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("cargo", schema=None) as b:
        b.add_column(sa.Column("valor_referencia", sa.Numeric(14, 2), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("cargo", schema=None) as b:
        b.drop_column("valor_referencia")
