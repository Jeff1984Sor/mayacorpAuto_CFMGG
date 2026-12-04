"""faturamento: campos extras na fatura e na nota (nº de autorização etc.)

Revision ID: e8b2d1f0a003
Revises: e8b2d1f0a002
"""

from collections.abc import Sequence

import sqlalchemy as sa  # noqa: F401

from alembic import op  # noqa: F401

revision: str = "e8b2d1f0a003"
down_revision: str | Sequence[str] | None = "e8b2d1f0a002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # por cliente: a lista de campos da fatura e da nota (rótulo, de onde vem, onde sai, obrigatório)
    with op.batch_alter_table("tomador") as batch_op:
        batch_op.add_column(sa.Column("campos_nota", sa.JSON(), nullable=True))
    # valores digitados (campos livres): na revisão até virar fatura, depois na fatura
    with op.batch_alter_table("fat_revisao") as batch_op:
        batch_op.add_column(sa.Column("campos_valores", sa.JSON(), nullable=True))
    with op.batch_alter_table("fatura") as batch_op:
        batch_op.add_column(sa.Column("campos_valores", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("fatura") as batch_op:
        batch_op.drop_column("campos_valores")
    with op.batch_alter_table("fat_revisao") as batch_op:
        batch_op.drop_column("campos_valores")
    with op.batch_alter_table("tomador") as batch_op:
        batch_op.drop_column("campos_nota")
