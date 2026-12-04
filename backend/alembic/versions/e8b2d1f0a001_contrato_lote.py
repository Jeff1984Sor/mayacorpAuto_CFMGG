"""faturamento: campos do contrato (vencimento, forma de pagamento, revisor) e alteração em lote

Revision ID: e8b2d1f0a001
Revises: d7a1c0e0a005
"""

from collections.abc import Sequence

import sqlalchemy as sa  # noqa: F401

from alembic import op  # noqa: F401

revision: str = "e8b2d1f0a001"
down_revision: str | Sequence[str] | None = "d7a1c0e0a005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
