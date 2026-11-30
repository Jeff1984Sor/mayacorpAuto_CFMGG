"""RH · ponto, desempenho e recrutamento

Revision ID: d7a1c0e0a004
Revises: d7a1c0e0a003
"""

from collections.abc import Sequence

import sqlalchemy as sa  # noqa: F401

from alembic import op  # noqa: F401

revision: str = "d7a1c0e0a004"
down_revision: str | Sequence[str] | None = "d7a1c0e0a003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
