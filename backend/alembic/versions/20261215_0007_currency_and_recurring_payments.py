"""Add display currency preferences and recurring financial commitments.

Revision ID: 20261215_0007
Revises: 20261214_0006
Create Date: 2026-12-15
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261215_0007"
down_revision: Union[str, None] = "20261214_0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("display_currency", sa.String(length=3), server_default="RUB", nullable=False),
    )
    op.create_check_constraint(
        "ck_users_display_currency_format",
        "users",
        "length(display_currency) = 3 AND display_currency = upper(display_currency)",
    )
    op.create_table(
        "recurring_payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("amount", sa.Numeric(precision=19, scale=4), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("frequency", sa.String(length=10), nullable=False),
        sa.Column("interval", sa.Integer(), server_default="1", nullable=False),
        sa.Column("next_due_date", sa.Date(), nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_recurring_payments_amount_positive"),
        sa.CheckConstraint(
            "frequency IN ('weekly', 'monthly', 'yearly')",
            name="ck_recurring_payments_frequency",
        ),
        sa.CheckConstraint("interval >= 1", name="ck_recurring_payments_interval_positive"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_recurring_payments_user_due",
        "recurring_payments",
        ["user_id", "is_active", "next_due_date"],
    )
    op.add_column("transactions", sa.Column("recurring_payment_id", sa.Uuid(), nullable=True))
    op.add_column("transactions", sa.Column("recurring_due_date", sa.Date(), nullable=True))
    op.create_foreign_key(
        "fk_transactions_recurring_payment_id_recurring_payments",
        "transactions", "recurring_payments", ["recurring_payment_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint(
        "uq_transactions_recurring_occurrence",
        "transactions",
        ["recurring_payment_id", "recurring_due_date"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_transactions_recurring_occurrence", "transactions", type_="unique")
    op.drop_constraint(
        "fk_transactions_recurring_payment_id_recurring_payments",
        "transactions",
        type_="foreignkey",
    )
    op.drop_column("transactions", "recurring_due_date")
    op.drop_column("transactions", "recurring_payment_id")
    op.drop_index("ix_recurring_payments_user_due", table_name="recurring_payments")
    op.drop_table("recurring_payments")
    op.drop_constraint("ck_users_display_currency_format", "users", type_="check")
    op.drop_column("users", "display_currency")
