"""Set RUB as the default currency for new accounts.

Revision ID: 20261214_0005
Revises: 20261214_0004
Create Date: 2026-12-14
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261214_0005"
down_revision: Union[str, None] = "20261214_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "accounts",
        "currency",
        existing_type=sa.String(length=3),
        existing_nullable=False,
        server_default=sa.text("'RUB'"),
    )


def downgrade() -> None:
    op.alter_column(
        "accounts",
        "currency",
        existing_type=sa.String(length=3),
        existing_nullable=False,
        server_default=None,
    )
