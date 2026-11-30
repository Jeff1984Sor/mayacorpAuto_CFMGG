"""RH · treinamentos

Revision ID: d7a1c0e0a005
Revises: d7a1c0e0a004
"""

from collections.abc import Sequence

import sqlalchemy as sa  # noqa: F401

from alembic import op  # noqa: F401

revision: str = "d7a1c0e0a005"
down_revision: str | Sequence[str] | None = "d7a1c0e0a004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
