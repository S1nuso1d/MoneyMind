"""Create user-owned transaction categories.

Revision ID: 20261214_0004
Revises: 20261214_0003
Create Date: 2026-12-14
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261214_0004"
down_revision: Union[str, None] = "20261214_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column(
            "color",
            sa.String(length=7),
            server_default="#64748b",
            nullable=False,
        ),
        sa.Column("icon", sa.String(length=32), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('income', 'expense')",
            name="ck_categories_kind",
        ),
        sa.CheckConstraint(
            "length(trim(name)) > 0",
            name="ck_categories_name_not_empty",
        ),
        sa.CheckConstraint(
            "length(color) = 7 AND color LIKE '#%'",
            name="ck_categories_color_format",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_categories_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_categories"),
        sa.UniqueConstraint(
            "user_id",
            "kind",
            "name",
            name="uq_categories_user_kind_name",
        ),
    )


def downgrade() -> None:
    op.drop_table("categories")
