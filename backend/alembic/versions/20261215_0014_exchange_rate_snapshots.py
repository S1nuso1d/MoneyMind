"""Store immutable exchange-rate snapshots.

Revision ID: 20261215_0014
Revises: 20261215_0013
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261215_0014"
down_revision: Union[str, None] = "20261215_0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "exchange_rates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("base_currency", sa.String(length=3), nullable=False),
        sa.Column("quote_currency", sa.String(length=3), nullable=False),
        sa.Column("rate", sa.Numeric(precision=24, scale=12), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("provider_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(base_currency) = 3 AND base_currency = upper(base_currency)",
            name="ck_exchange_rates_base_currency_format",
        ),
        sa.CheckConstraint(
            "length(quote_currency) = 3 AND quote_currency = upper(quote_currency)",
            name="ck_exchange_rates_quote_currency_format",
        ),
        sa.CheckConstraint(
            "base_currency <> quote_currency",
            name="ck_exchange_rates_distinct_currencies",
        ),
        sa.CheckConstraint("rate > 0", name="ck_exchange_rates_rate_positive"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_exchange_rates_pair_fetched",
        "exchange_rates",
        ["base_currency", "quote_currency", "fetched_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_exchange_rates_pair_fetched", table_name="exchange_rates")
    op.drop_table("exchange_rates")
