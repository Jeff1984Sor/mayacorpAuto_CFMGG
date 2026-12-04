"""faturamento: campos do contrato (vencimento, forma de pagamento, revisor) e alteração em lote

Revision ID: e8b2d1f0a001
Revises: d7a1c0e0a005
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e8b2d1f0a001"
down_revision: str | Sequence[str] | None = "d7a1c0e0a005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("fat_contrato", schema=None) as batch_op:
        batch_op.add_column(sa.Column("vencimento_modo", sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column("vencimento_dia", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("forma_pagamento", sa.String(length=15), nullable=True))
        batch_op.add_column(sa.Column("revisor_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(batch_op.f("fk_fat_contrato_revisor_id_usuario"), "usuario", ["revisor_id"], ["id"])
    with op.batch_alter_table("fat_caso", schema=None) as batch_op:
        batch_op.add_column(sa.Column("revisor_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(batch_op.f("fk_fat_caso_revisor_id_usuario"), "usuario", ["revisor_id"], ["id"])
    with op.batch_alter_table("fat_revisao", schema=None) as batch_op:
        batch_op.add_column(sa.Column("pagadores", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("vencimento_modo", sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column("vencimento_dia", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("vencimento_data", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("forma_pagamento", sa.String(length=15), nullable=True))
    with op.batch_alter_table("fatura", schema=None) as batch_op:
        batch_op.add_column(sa.Column("forma_pagamento", sa.String(length=15), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("fatura", schema=None) as batch_op:
        batch_op.drop_column("forma_pagamento")
    with op.batch_alter_table("fat_revisao", schema=None) as batch_op:
        for c in ("forma_pagamento", "vencimento_data", "vencimento_dia", "vencimento_modo", "pagadores"):
            batch_op.drop_column(c)
    with op.batch_alter_table("fat_caso", schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f("fk_fat_caso_revisor_id_usuario"), type_="foreignkey")
        batch_op.drop_column("revisor_id")
    with op.batch_alter_table("fat_contrato", schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f("fk_fat_contrato_revisor_id_usuario"), type_="foreignkey")
        for c in ("revisor_id", "forma_pagamento", "vencimento_dia", "vencimento_modo"):
            batch_op.drop_column(c)
