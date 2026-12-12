"""contrato com mais de um revisor (os demais; o principal segue em fat_contrato.revisor_id)

Revision ID: a3b5c7d9e1f2
Revises: f1a2c3d4e506
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a3b5c7d9e1f2"
down_revision: str | Sequence[str] | None = "f1a2c3d4e506"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fat_contrato_revisor",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("contrato_id", sa.Integer(), sa.ForeignKey("fat_contrato.id", ondelete="CASCADE"), nullable=False),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.UniqueConstraint("contrato_id", "usuario_id", name="uq_fat_contrato_revisor"),
    )
    op.create_index("ix_fat_contrato_revisor_contrato_id", "fat_contrato_revisor", ["contrato_id"])
    op.create_index("ix_fat_contrato_revisor_usuario_id", "fat_contrato_revisor", ["usuario_id"])


def downgrade() -> None:
    op.drop_table("fat_contrato_revisor")
