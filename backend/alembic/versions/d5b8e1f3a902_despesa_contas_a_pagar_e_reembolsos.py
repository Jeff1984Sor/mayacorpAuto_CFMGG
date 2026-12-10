"""despesa do caso → Contas a pagar e pedidos de reembolso dos profissionais

- fat_despesa.conta_pagar_id: a conta a pagar da despesa (uma despesa, no máximo uma conta; o reembolso agrupado põe
  várias despesas do mesmo profissional numa conta só, por isso não é UNIQUE);
- fat_despesa.reembolso_*: o pedido de reembolso (quem pagou do próprio bolso, situação, motivo da recusa, quem decidiu);
- fat_config.reembolso_*: se exige comprovante para aprovar e o limite por pedido (só alerta; quem aprova é o administrador);
- perfis que já existem ganham `reembolsos` (ver a tela, pagar) na medida do que têm em Contas a pagar.

Revision ID: d5b8e1f3a902
Revises: c4e7a2b9d801
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d5b8e1f3a902"
down_revision: str | Sequence[str] | None = "c4e7a2b9d801"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("fat_despesa", schema=None) as b:
        b.add_column(sa.Column("conta_pagar_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("reembolso_usuario_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("reembolso_status", sa.String(length=12), nullable=True))
        b.add_column(sa.Column("reembolso_motivo", sa.Text(), nullable=True))
        b.add_column(sa.Column("reembolso_decidido_por_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("reembolso_decidido_em", sa.DateTime(timezone=True), nullable=True))
        b.create_index(b.f("ix_fat_despesa_conta_pagar_id"), ["conta_pagar_id"], unique=False)
        b.create_index(b.f("ix_fat_despesa_reembolso_usuario_id"), ["reembolso_usuario_id"], unique=False)
        b.create_index(b.f("ix_fat_despesa_reembolso_status"), ["reembolso_status"], unique=False)
        b.create_foreign_key(b.f("fk_fat_despesa_conta_pagar_id_fin_conta_pagar"), "fin_conta_pagar", ["conta_pagar_id"], ["id"],
                             ondelete="SET NULL")
        b.create_foreign_key(b.f("fk_fat_despesa_reembolso_usuario_id_usuario"), "usuario", ["reembolso_usuario_id"], ["id"])
        b.create_foreign_key(b.f("fk_fat_despesa_reembolso_decidido_por_id_usuario"), "usuario", ["reembolso_decidido_por_id"], ["id"])
    with op.batch_alter_table("fat_config", schema=None) as b:
        b.add_column(sa.Column("reembolso_exige_comprovante", sa.Boolean(), server_default=sa.true(), nullable=False))
        b.add_column(sa.Column("reembolso_limite", sa.Numeric(precision=15, scale=2), nullable=True))

    # quem vê contas a pagar vê os reembolsos; quem dá baixa paga. Aprovar é só do administrador (não é permissão).
    conn = op.get_bind()
    perfis = sa.table("perfil_acesso", sa.column("id", sa.Integer), sa.column("permissoes", sa.JSON))
    for pid, permissoes in conn.execute(sa.select(perfis.c.id, perfis.c.permissoes)).all():
        atuais = json.loads(permissoes) if isinstance(permissoes, str) else list(permissoes or [])
        novas = [nova for tem, nova in (("contas_pagar.ver", "reembolsos.ver"), ("contas_pagar.pagar", "reembolsos.pagar"))
                 if tem in atuais and nova not in atuais]
        if novas and "reembolsos.ver" not in atuais + novas:
            novas.append("reembolsos.ver")
        if novas:
            conn.execute(perfis.update().where(perfis.c.id == pid).values(permissoes=sorted(atuais + novas)))


def downgrade() -> None:
    with op.batch_alter_table("fat_config", schema=None) as b:
        b.drop_column("reembolso_limite")
        b.drop_column("reembolso_exige_comprovante")
    with op.batch_alter_table("fat_despesa", schema=None) as b:
        b.drop_constraint(b.f("fk_fat_despesa_reembolso_decidido_por_id_usuario"), type_="foreignkey")
        b.drop_constraint(b.f("fk_fat_despesa_reembolso_usuario_id_usuario"), type_="foreignkey")
        b.drop_constraint(b.f("fk_fat_despesa_conta_pagar_id_fin_conta_pagar"), type_="foreignkey")
        b.drop_index(b.f("ix_fat_despesa_reembolso_status"))
        b.drop_index(b.f("ix_fat_despesa_reembolso_usuario_id"))
        b.drop_index(b.f("ix_fat_despesa_conta_pagar_id"))
        for c in ("reembolso_decidido_em", "reembolso_decidido_por_id", "reembolso_motivo", "reembolso_status", "reembolso_usuario_id",
                  "conta_pagar_id"):
            b.drop_column(c)
