from sqlalchemy import BigInteger, UniqueConstraint, Uuid

from app.models import User


def test_user_model_has_uuid_primary_key() -> None:
    column = User.__table__.c.id

    assert isinstance(column.type, Uuid)
    assert column.primary_key is True


def test_user_model_requires_unique_telegram_id() -> None:
    column = User.__table__.c.telegram_id
    constraints = {
        constraint.name: constraint
        for constraint in User.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }

    assert isinstance(column.type, BigInteger)
    assert column.nullable is False
    assert "uq_users_telegram_id" in constraints
    assert [item.name for item in constraints["uq_users_telegram_id"].columns] == [
        "telegram_id"
    ]


def test_user_timestamps_are_timezone_aware() -> None:
    assert User.__table__.c.created_at.type.timezone is True
    assert User.__table__.c.updated_at.type.timezone is True
