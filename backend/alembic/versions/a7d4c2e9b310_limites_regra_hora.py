"""faturamento: limites da regra por hora (mínimo/máximo por faturamento, banco de horas, crédito, teto da regra)

Revision ID: a7d4c2e9b310
Revises: f3c9a1d7e201
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a7d4c2e9b310"
down_revision: str | Sequence[str] | None = "f3c9a1d7e201"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # tudo desligado por padrão: regra sem limites cobra exatamente como antes
    with op.batch_alter_table("fat_regra") as batch_op:
        batch_op.add_column(sa.Column("limite_faturamento", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column("limite_minimo", sa.Numeric(15, 2), nullable=True))
        batch_op.add_column(sa.Column("limite_maximo", sa.Numeric(15, 2), nullable=True))
        batch_op.add_column(sa.Column("limite_excedente", sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column("limite_desconto", sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column("limite_complemento", sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column("limite_banco", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column("limite_banco_valor", sa.Numeric(15, 2), nullable=True))
        batch_op.add_column(sa.Column("limite_regra", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column("limite_regra_valor", sa.Numeric(15, 2), nullable=True))
        batch_op.add_column(sa.Column("limite_regra_modo", sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column("limite_regra_forma", sa.String(length=10), nullable=True))
    with op.batch_alter_table("fat_fatura_item") as batch_op:
        batch_op.add_column(sa.Column("limite", sa.JSON(), nullable=True))
    with op.batch_alter_table("fat_revisao_item") as batch_op:
        batch_op.add_column(sa.Column("limite", sa.JSON(), nullable=True))
    # extrato do banco de horas e do crédito do cliente (o saldo é sempre a soma dos movimentos)
    op.create_table(
        "fat_regra_saldo_mov",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("regra_id", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=10), nullable=False),
        sa.Column("sentido", sa.String(length=10), nullable=False),
        sa.Column("valor", sa.Numeric(15, 2), nullable=False),
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=False),
        sa.Column("fatura_id", sa.Integer(), nullable=True),
        sa.Column("revisao_id", sa.Integer(), nullable=True),
        sa.Column("estorno_de_id", sa.Integer(), nullable=True),
        sa.Column("manual", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("usuario_id", sa.Integer(), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(["regra_id"], ["fat_regra.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["fatura_id"], ["fatura.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["revisao_id"], ["fat_revisao.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["estorno_de_id"], ["fat_regra_saldo_mov.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuario.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fat_regra_saldo_mov_tenant_id"), "fat_regra_saldo_mov", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_fat_regra_saldo_mov_regra_id"), "fat_regra_saldo_mov", ["regra_id"], unique=False)
    op.create_index(op.f("ix_fat_regra_saldo_mov_fatura_id"), "fat_regra_saldo_mov", ["fatura_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_fat_regra_saldo_mov_fatura_id"), table_name="fat_regra_saldo_mov")
    op.drop_index(op.f("ix_fat_regra_saldo_mov_regra_id"), table_name="fat_regra_saldo_mov")
    op.drop_index(op.f("ix_fat_regra_saldo_mov_tenant_id"), table_name="fat_regra_saldo_mov")
    op.drop_table("fat_regra_saldo_mov")
    with op.batch_alter_table("fat_revisao_item") as batch_op:
        batch_op.drop_column("limite")
    with op.batch_alter_table("fat_fatura_item") as batch_op:
        batch_op.drop_column("limite")
    with op.batch_alter_table("fat_regra") as batch_op:
        for c in ("limite_regra_forma", "limite_regra_modo", "limite_regra_valor", "limite_regra", "limite_banco_valor",
                  "limite_banco", "limite_complemento", "limite_desconto", "limite_excedente", "limite_maximo",
                  "limite_minimo", "limite_faturamento"):
            batch_op.drop_column(c)
