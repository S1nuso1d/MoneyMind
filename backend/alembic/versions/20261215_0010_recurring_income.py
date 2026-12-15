"""Add income or expense kind to recurring payment rules.

Revision ID: 20261215_0010
Revises: 20261215_0009
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261215_0010"
down_revision: Union[str, None] = "20261215_0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "recurring_payments",
        sa.Column("kind", sa.String(10), server_default="expense", nullable=False),
    )
    op.create_check_constraint(
        "ck_recurring_payments_kind",
        "recurring_payments",
        "kind IN ('income', 'expense')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_recurring_payments_kind", "recurring_payments", type_="check"
    )
    op.drop_column("recurring_payments", "kind")
