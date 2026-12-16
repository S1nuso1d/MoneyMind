"""Enforce uniqueness for account-independent budgets.

Revision ID: 20261215_0011
Revises: 20261215_0010
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261215_0011"
down_revision: Union[str, None] = "20261215_0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "uq_budgets_global_scope",
        "budgets",
        ["user_id", "category", "period", "starts_on"],
        unique=True,
        postgresql_where=sa.text("account_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_budgets_global_scope", table_name="budgets")
