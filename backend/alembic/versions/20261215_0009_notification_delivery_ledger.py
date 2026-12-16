"""Track delivered Telegram notifications to prevent duplicate reminders.

Revision ID: 20261215_0009
Revises: 20261215_0008
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261215_0009"
down_revision: Union[str, None] = "20261215_0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "notification_deliveries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_key", sa.String(200), nullable=False),
        sa.Column(
            "sent_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "user_id", "event_key", name="uq_notification_deliveries_user_event"
        ),
    )
    op.create_index(
        "ix_notification_deliveries_user_id", "notification_deliveries", ["user_id"]
    )
    op.create_index(
        "ix_notification_deliveries_sent_at", "notification_deliveries", ["sent_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_notification_deliveries_sent_at", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_user_id", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")
