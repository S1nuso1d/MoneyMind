"""Preserve original calendar anchors for recurring schedules.

Revision ID: 20261215_0013
Revises: 20261215_0012
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261215_0013"
down_revision: Union[str, None] = "20261215_0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "recurring_payments",
        sa.Column("anchor_day", sa.Integer(), nullable=True),
    )
    op.add_column(
        "recurring_payments",
        sa.Column("anchor_month", sa.Integer(), nullable=True),
    )
    op.execute(
        """
        UPDATE recurring_payments
        SET anchor_day = EXTRACT(DAY FROM next_due_date)::integer,
            anchor_month = EXTRACT(MONTH FROM next_due_date)::integer
        """
    )
    op.alter_column("recurring_payments", "anchor_day", nullable=False)
    op.alter_column("recurring_payments", "anchor_month", nullable=False)
    op.create_check_constraint(
        "ck_recurring_payments_anchor_day",
        "recurring_payments",
        "anchor_day BETWEEN 1 AND 31",
    )
    op.create_check_constraint(
        "ck_recurring_payments_anchor_month",
        "recurring_payments",
        "anchor_month BETWEEN 1 AND 12",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_recurring_payments_anchor_month", "recurring_payments", type_="check"
    )
    op.drop_constraint(
        "ck_recurring_payments_anchor_day", "recurring_payments", type_="check"
    )
    op.drop_column("recurring_payments", "anchor_month")
    op.drop_column("recurring_payments", "anchor_day")
