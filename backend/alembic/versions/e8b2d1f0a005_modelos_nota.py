"""faturamento: modelos de nota (NH/ND)

Revision ID: e8b2d1f0a005
Revises: e8b2d1f0a004
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e8b2d1f0a005"
down_revision: str | Sequence[str] | None = "e8b2d1f0a004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LIGADOS = ["mostrar_logo", "mostrar_emitente", "mostrar_endereco_cliente", "mostrar_contrato", "mostrar_casos",
            "mostrar_rps", "mostrar_campos_cliente", "mostrar_total_horas", "mostrar_tributos", "mostrar_pagamento",
            "mostrar_pix", "mostrar_instrucoes", "col_data", "col_integrante", "col_categoria", "col_valor_hora",
            "col_horas", "col_valor", "col_descricao"]


def upgrade() -> None:
    # os 2 padrões (NH e ND) de cada escritório nascem sozinhos na primeira leitura (modelos_nota.garantir_modelos)
    op.create_table(
        "fat_modelo_nota",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(length=100), nullable=False),
        sa.Column("tipo", sa.String(length=15), nullable=False),
        sa.Column("sistema", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("padrao", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("ativo", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("idioma", sa.String(length=2), server_default="pt", nullable=False),
        sa.Column("titulo", sa.String(length=150), nullable=False),
        sa.Column("subtitulo", sa.String(length=200), nullable=True),
        sa.Column("observacao", sa.Text(), nullable=True),
        sa.Column("texto_final", sa.Text(), nullable=True),
        sa.Column("instrucoes_pagamento", sa.Text(), nullable=True),
        sa.Column("instrucoes", sa.JSON(), nullable=True),
        sa.Column("rodape", sa.Text(), nullable=True),
        sa.Column("cor_destaque", sa.String(length=7), nullable=True),
        *[sa.Column(c, sa.Boolean(), server_default=sa.true(), nullable=False) for c in _LIGADOS],
        sa.Column("itens_modo", sa.String(length=10), server_default="detalhado", nullable=False),
        sa.Column("agrupamento", sa.String(length=30), server_default="nenhum", nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fat_modelo_nota_tenant_id"), "fat_modelo_nota", ["tenant_id"], unique=False)
    # cliente: modelo próprio da NH e da ND (vazio = o padrão do tipo)
    with op.batch_alter_table("tomador") as batch_op:
        batch_op.add_column(sa.Column("modelo_nh_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("modelo_nd_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("tomador") as batch_op:
        batch_op.drop_column("modelo_nd_id")
        batch_op.drop_column("modelo_nh_id")
    op.drop_index(op.f("ix_fat_modelo_nota_tenant_id"), table_name="fat_modelo_nota")
    op.drop_table("fat_modelo_nota")
