"""faturamento: histórico de versões da revisão

Revision ID: e8b2d1f0a002
Revises: e8b2d1f0a001
"""

from collections.abc import Sequence

import sqlalchemy as sa

import app.core.db
from alembic import op

revision: str = "e8b2d1f0a002"
down_revision: str | Sequence[str] | None = "e8b2d1f0a001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fat_revisao_versao",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("revisao_id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=15), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=True),
        sa.Column("usuario_nome", sa.String(length=150), nullable=True),
        sa.Column("resumo", sa.JSON(), nullable=False),
        sa.Column("itens", sa.JSON(), nullable=False),
        sa.Column("observacao", sa.Text(), nullable=True),
        sa.Column("total", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("qtd_itens", sa.Integer(), nullable=False),
        sa.Column("fatura_id", sa.Integer(), nullable=True),
        sa.Column("reconstruida", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("criado_em", app.core.db.UtcDateTime(timezone=True), nullable=False),
        sa.Column("atualizado_em", app.core.db.UtcDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["revisao_id"], ["fat_revisao.id"], name=op.f("fk_fat_revisao_versao_revisao_id_fat_revisao"),
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuario.id"], name=op.f("fk_fat_revisao_versao_usuario_id_usuario")),
        sa.ForeignKeyConstraint(["fatura_id"], ["fatura.id"], name=op.f("fk_fat_revisao_versao_fatura_id_fatura")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fat_revisao_versao")),
        sa.UniqueConstraint("revisao_id", "numero", name="uq_fat_revisao_versao_numero"),
    )
    op.create_index(op.f("ix_fat_revisao_versao_revisao_id"), "fat_revisao_versao", ["revisao_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_fat_revisao_versao_revisao_id"), table_name="fat_revisao_versao")
    op.drop_table("fat_revisao_versao")
