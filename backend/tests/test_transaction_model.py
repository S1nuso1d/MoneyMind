from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, Uuid

from app.models import Account, Transaction


def test_transaction_model_uses_uuid_primary_key() -> None:
    column = Transaction.__table__.c.id

    assert isinstance(column.type, Uuid)
    assert column.primary_key is True


def test_transaction_belongs_to_an_account_without_cascade_delete() -> None:
    column = Transaction.__table__.c.account_id
    foreign_key = next(iter(column.foreign_keys))

    assert column.nullable is False
    assert foreign_key.target_fullname == "accounts.id"
    assert foreign_key.ondelete == "RESTRICT"
    assert Account.transactions.property.back_populates == "account"


def test_transaction_kind_is_limited_to_income_and_expense() -> None:
    column = Transaction.__table__.c.kind
    constraints = {
        constraint.name
        for constraint in Transaction.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    }

    assert isinstance(column.type, String)
    assert column.type.length == 10
    assert "ck_transactions_kind" in constraints


def test_transaction_amount_uses_positive_decimal_precision() -> None:
    column = Transaction.__table__.c.amount
    constraints = {
        constraint.name
        for constraint in Transaction.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    }

    assert isinstance(column.type, Numeric)
    assert column.type.precision == 19
    assert column.type.scale == 4
    assert "ck_transactions_amount_positive" in constraints


def test_transaction_optional_details_have_bounded_lengths() -> None:
    category = Transaction.__table__.c.category
    description = Transaction.__table__.c.description

    assert isinstance(category.type, String)
    assert category.type.length == 80
    assert category.nullable is True
    assert isinstance(description.type, String)
    assert description.type.length == 500
    assert description.nullable is True


def test_transaction_dates_are_timezone_aware() -> None:
    assert isinstance(Transaction.__table__.c.occurred_at.type, DateTime)
    assert Transaction.__table__.c.occurred_at.type.timezone is True
    assert Transaction.__table__.c.created_at.type.timezone is True
    assert Transaction.__table__.c.updated_at.type.timezone is True


def test_transaction_has_account_and_date_index() -> None:
    indexes = {
        index.name: index
        for index in Transaction.__table__.indexes
        if isinstance(index, Index)
    }

    assert "ix_transactions_account_occurred_at" in indexes
    assert [column.name for column in indexes["ix_transactions_account_occurred_at"].columns] == [
        "account_id",
        "occurred_at",
    ]
