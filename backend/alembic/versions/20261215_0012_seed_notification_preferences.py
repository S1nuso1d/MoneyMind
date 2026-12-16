"""Create default notification preferences for existing users.

Revision ID: 20261215_0012
Revises: 20261215_0011
"""
from typing import Sequence, Union

from alembic import op

revision: str = "20261215_0012"
down_revision: Union[str, None] = "20261215_0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Preserve the model defaults while ensuring existing accounts are eligible
    # for notifications immediately after deployment.
    op.execute(
        """
        INSERT INTO notification_preferences (user_id)
        SELECT id FROM users
        ON CONFLICT (user_id) DO NOTHING
        """
    )


def downgrade() -> None:
    # This is intentionally a data-preserving migration. Deleting these rows
    # could erase notification preferences users changed after deployment.
    pass
