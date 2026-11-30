"""RH · férias, ausências, benefícios, onboarding e portal

Revision ID: d7a1c0e0a003
Revises: d7a1c0e0a002
"""

from collections.abc import Sequence

import sqlalchemy as sa  # noqa: F401

from alembic import op  # noqa: F401

revision: str = "d7a1c0e0a003"
down_revision: str | Sequence[str] | None = "d7a1c0e0a002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
