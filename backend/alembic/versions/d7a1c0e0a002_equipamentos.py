"""RH · equipamentos

Revision ID: d7a1c0e0a002
Revises: d7a1c0e0a001
"""

from collections.abc import Sequence

import sqlalchemy as sa  # noqa: F401

from alembic import op  # noqa: F401

revision: str = "d7a1c0e0a002"
down_revision: str | Sequence[str] | None = "d7a1c0e0a001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
