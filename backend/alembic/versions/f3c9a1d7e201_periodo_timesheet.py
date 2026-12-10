"""faturamento: período de lançamento de timesheet e exceções por profissional

Revision ID: f3c9a1d7e201
Revises: e8b2d1f0a005
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f3c9a1d7e201"
down_revision: str | Sequence[str] | None = "e8b2d1f0a005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # sem nenhum período cadastrado o recurso fica desligado (lançamento livre, como antes)
    op.create_table(
        "fat_ts_periodo",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("data_inicial", sa.Date(), nullable=False),
        sa.Column("data_final", sa.Date(), nullable=False),
        sa.Column("prazo_lancamento", sa.Date(), nullable=True),
        sa.Column("criado_por_id", sa.Integer(), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(["criado_por_id"], ["usuario.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fat_ts_periodo_tenant_id"), "fat_ts_periodo", ["tenant_id"], unique=False)
    op.create_table(
        "fat_ts_excecao",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("profissional_id", sa.Integer(), nullable=False),
        sa.Column("data_ts_de", sa.Date(), nullable=False),
        sa.Column("data_ts_ate", sa.Date(), nullable=False),
        sa.Column("disponivel_de", sa.Date(), nullable=False),
        sa.Column("disponivel_ate", sa.Date(), nullable=False),
        sa.Column("ativa", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("motivo", sa.String(length=300), nullable=True),
        sa.Column("criado_por_id", sa.Integer(), nullable=True),
        sa.Column("cancelado_por_id", sa.Integer(), nullable=True),
        sa.Column("cancelado_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(["profissional_id"], ["usuario.id"]),
        sa.ForeignKeyConstraint(["criado_por_id"], ["usuario.id"]),
        sa.ForeignKeyConstraint(["cancelado_por_id"], ["usuario.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fat_ts_excecao_tenant_id"), "fat_ts_excecao", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_fat_ts_excecao_profissional_id"), "fat_ts_excecao", ["profissional_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_fat_ts_excecao_profissional_id"), table_name="fat_ts_excecao")
    op.drop_index(op.f("ix_fat_ts_excecao_tenant_id"), table_name="fat_ts_excecao")
    op.drop_table("fat_ts_excecao")
    op.drop_index(op.f("ix_fat_ts_periodo_tenant_id"), table_name="fat_ts_periodo")
    op.drop_table("fat_ts_periodo")
