"""pedido de reembolso com categoria e subcategoria do Financeiro; aprovação opcional

- fat_despesa.fin_categoria_id / fin_subcategoria_id: a categoria (tipo despesa) da conta a pagar que nasce ao aprovar
  o reembolso; vazio = "Reembolso de despesas", como antes.
- fat_config.reembolso_exige_aprovacao (padrão sim, como antes): desligado, o pedido é aprovado sozinho.

Revision ID: e7c9a1b3d405
Revises: d5b8e1f3a902
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e7c9a1b3d405"
down_revision: str | Sequence[str] | None = "d5b8e1f3a902"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("fat_despesa", schema=None) as b:
        b.add_column(sa.Column("fin_categoria_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("fin_subcategoria_id", sa.Integer(), nullable=True))
        b.create_foreign_key(b.f("fk_fat_despesa_fin_categoria_id_fin_categoria"), "fin_categoria", ["fin_categoria_id"], ["id"],
                             ondelete="SET NULL")
        b.create_foreign_key(b.f("fk_fat_despesa_fin_subcategoria_id_fin_subcategoria"), "fin_subcategoria",
                             ["fin_subcategoria_id"], ["id"], ondelete="SET NULL")
    with op.batch_alter_table("fat_config", schema=None) as b:
        b.add_column(sa.Column("reembolso_exige_aprovacao", sa.Boolean(), server_default=sa.true(), nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("fat_config", schema=None) as b:
        b.drop_column("reembolso_exige_aprovacao")
    with op.batch_alter_table("fat_despesa", schema=None) as b:
        b.drop_constraint(b.f("fk_fat_despesa_fin_subcategoria_id_fin_subcategoria"), type_="foreignkey")
        b.drop_constraint(b.f("fk_fat_despesa_fin_categoria_id_fin_categoria"), type_="foreignkey")
        b.drop_column("fin_subcategoria_id")
        b.drop_column("fin_categoria_id")
