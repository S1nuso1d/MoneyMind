from sqlalchemy import CheckConstraint, Numeric, String, UniqueConstraint, Uuid

from app.models import Account, User


def test_account_model_uses_uuid_primary_key() -> None:
    column = Account.__table__.c.id

    assert isinstance(column.type, Uuid)
    assert column.primary_key is True


def test_account_belongs_to_a_user_without_cascade_delete() -> None:
    column = Account.__table__.c.user_id
    foreign_key = next(iter(column.foreign_keys))

    assert column.nullable is False
    assert foreign_key.target_fullname == "users.id"
    assert foreign_key.ondelete == "RESTRICT"
    assert User.accounts.property.back_populates == "user"


def test_account_name_is_unique_per_user_and_non_empty() -> None:
    constraints = {
        constraint.name: constraint
        for constraint in Account.__table__.constraints
        if isinstance(constraint, (CheckConstraint, UniqueConstraint))
    }

    assert "uq_accounts_user_id_name" in constraints
    assert "ck_accounts_name_not_empty" in constraints


def test_account_currency_uses_three_character_uppercase_code() -> None:
    column = Account.__table__.c.currency
    constraints = {
        constraint.name
        for constraint in Account.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    }

    assert isinstance(column.type, String)
    assert column.type.length == 3
    assert "ck_accounts_currency_format" in constraints


def test_account_opening_balance_uses_decimal_precision() -> None:
    column = Account.__table__.c.opening_balance

    assert isinstance(column.type, Numeric)
    assert column.type.precision == 19
    assert column.type.scale == 4
    assert column.nullable is False
