from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Numeric,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ExchangeRate(Base):
    """An immutable snapshot of a provider's exchange rate."""

    __tablename__ = "exchange_rates"
    __table_args__ = (
        CheckConstraint(
            "length(base_currency) = 3 AND base_currency = upper(base_currency)",
            name="ck_exchange_rates_base_currency_format",
        ),
        CheckConstraint(
            "length(quote_currency) = 3 AND quote_currency = upper(quote_currency)",
            name="ck_exchange_rates_quote_currency_format",
        ),
        CheckConstraint(
            "base_currency <> quote_currency",
            name="ck_exchange_rates_distinct_currencies",
        ),
        CheckConstraint("rate > 0", name="ck_exchange_rates_rate_positive"),
        Index(
            "ix_exchange_rates_pair_fetched",
            "base_currency",
            "quote_currency",
            "fetched_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    quote_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    rate: Mapped[Decimal] = mapped_column(Numeric(precision=24, scale=12), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
