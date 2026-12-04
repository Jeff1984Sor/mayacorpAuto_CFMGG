"""faturamento: regra de retenção do escritório (sem retenção, com retenção, gross up)

Revision ID: e8b2d1f0a004
Revises: e8b2d1f0a003
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e8b2d1f0a004"
down_revision: str | Sequence[str] | None = "e8b2d1f0a003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # regra do escritório: "com" é o comportamento de antes (nada muda para quem já usa)
    with op.batch_alter_table("fat_config") as batch_op:
        batch_op.add_column(sa.Column("regra_retencao", sa.String(length=10), nullable=False, server_default="com"))
    # por cliente (vazio = a do escritório)
    with op.batch_alter_table("tomador") as batch_op:
        batch_op.add_column(sa.Column("regra_retencao", sa.String(length=10), nullable=True))
    # a regra que valeu na fatura e, no gross up, o acréscimo (bruto − líquido)
    with op.batch_alter_table("fatura") as batch_op:
        batch_op.add_column(sa.Column("regra_retencao", sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column("gross_up", sa.Numeric(15, 2), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("fatura") as batch_op:
        batch_op.drop_column("gross_up")
        batch_op.drop_column("regra_retencao")
    with op.batch_alter_table("tomador") as batch_op:
        batch_op.drop_column("regra_retencao")
    with op.batch_alter_table("fat_config") as batch_op:
        batch_op.drop_column("regra_retencao")
