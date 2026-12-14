from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Category(Base):
    """A user-owned income or expense category."""

    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "kind",
            "name",
            name="uq_categories_user_kind_name",
        ),
        CheckConstraint(
            "kind IN ('income', 'expense')",
            name="ck_categories_kind",
        ),
        CheckConstraint(
            "length(trim(name)) > 0",
            name="ck_categories_name_not_empty",
        ),
        CheckConstraint(
            "length(color) = 7 AND color LIKE '#%'",
            name="ck_categories_color_format",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    color: Mapped[str] = mapped_column(
        String(7),
        nullable=False,
        default="#64748b",
        server_default="#64748b",
    )
    icon: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
