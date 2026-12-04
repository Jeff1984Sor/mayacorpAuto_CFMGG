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
    pass


def downgrade() -> None:
    pass
