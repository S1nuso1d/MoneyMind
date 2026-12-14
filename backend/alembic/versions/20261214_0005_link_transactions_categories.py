"""Link transactions to categories and backfill existing labels.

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
    op.add_column(
        "transactions",
        sa.Column("category_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_transactions_category_id_categories",
        "transactions",
        "categories",
        ["category_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_transactions_category_id",
        "transactions",
        ["category_id"],
        unique=False,
    )

    op.execute(
        """
        INSERT INTO categories (id, user_id, kind, name)
        SELECT
            gen_random_uuid(),
            accounts.user_id,
            transactions.kind,
            trim(transactions.category)
        FROM transactions
        JOIN accounts ON accounts.id = transactions.account_id
        WHERE transactions.category IS NOT NULL
          AND length(trim(transactions.category)) > 0
        GROUP BY accounts.user_id, transactions.kind, trim(transactions.category)
        ON CONFLICT (user_id, kind, name) DO NOTHING
        """
    )
    op.execute(
        """
        UPDATE transactions
        SET category_id = categories.id
        FROM accounts, categories
        WHERE accounts.id = transactions.account_id
          AND categories.user_id = accounts.user_id
          AND categories.kind = transactions.kind
          AND categories.name = trim(transactions.category)
          AND transactions.category IS NOT NULL
          AND length(trim(transactions.category)) > 0
        """
    )


def downgrade() -> None:
    op.drop_index("ix_transactions_category_id", table_name="transactions")
    op.drop_constraint(
        "fk_transactions_category_id_categories",
        "transactions",
        type_="foreignkey",
    )
    op.drop_column("transactions", "category_id")
