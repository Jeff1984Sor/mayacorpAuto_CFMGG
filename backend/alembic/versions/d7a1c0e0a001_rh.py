"""RH · colaboradores

Revision ID: d7a1c0e0a001
Revises: c4e6a8b0d2f5
"""

from collections.abc import Sequence

import sqlalchemy as sa  # noqa: F401

from alembic import op  # noqa: F401

revision: str = "d7a1c0e0a001"
down_revision: str | Sequence[str] | None = "c4e6a8b0d2f5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
