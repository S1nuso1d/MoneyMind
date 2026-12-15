from sqlalchemy import Boolean, Date, Numeric, UniqueConstraint, Uuid

from app.models import RecurringPayment, Transaction


def test_recurring_payment_model_has_positive_amount_and_owner_fields():
    table = RecurringPayment.__table__
    assert isinstance(table.c.amount.type, Numeric)
    assert table.c.amount.nullable is False
    assert isinstance(table.c.user_id.type, Uuid)
    assert isinstance(table.c.account_id.type, Uuid)
    assert isinstance(table.c.next_due_date.type, Date)
    assert table.c.anchor_day.nullable is False
    assert table.c.anchor_month.nullable is False
    assert isinstance(table.c.is_active.type, Boolean)
    assert table.c.kind.default.arg == "expense"
    assert any(item.name == "ck_recurring_payments_kind" for item in table.constraints)
    assert any(item.name == "ck_recurring_payments_amount_positive" for item in table.constraints)


def test_transaction_has_unique_recurring_occurrence_key():
    constraints = [
        item for item in Transaction.__table__.constraints
        if isinstance(item, UniqueConstraint)
    ]
    assert any(item.name == "uq_transactions_recurring_occurrence" for item in constraints)
    assert isinstance(Transaction.__table__.c.recurring_due_date.type, Date)
    assert isinstance(Transaction.__table__.c.recurring_payment_id.type, Uuid)
    foreign_key = next(iter(Transaction.__table__.c.recurring_payment_id.foreign_keys))
    assert foreign_key.ondelete == "SET NULL"
