from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.main import app
from app.models import Category

client = TestClient(app)


class FakeResult:
    def __init__(self, items: list[object]) -> None:
        self.items = items

    def all(self) -> list[object]:
        return self.items


class FakeSession:
    def __init__(
        self,
        *,
        scalar_results: list[object | None] | None = None,
        items: list[object] | None = None,
    ) -> None:
        self.scalar_results = list(scalar_results or [])
        self.items = items or []
        self.statement = None
        self.added = None
        self.deleted = None
        self.committed = False

    async def scalar(self, statement: object) -> object | None:
        self.statement = statement
        return self.scalar_results.pop(0) if self.scalar_results else None

    async def scalars(self, statement: object) -> FakeResult:
        self.statement = statement
        return FakeResult(self.items)

    def add(self, instance: object) -> None:
        self.added = instance
        if isinstance(instance, Category):
            instance.id = uuid4()

    async def commit(self) -> None:
        self.committed = True

    async def refresh(self, instance: object) -> None:
        return None

    async def delete(self, instance: object) -> None:
        self.deleted = instance


@pytest.fixture
def user():
    return SimpleNamespace(id=uuid4(), telegram_id=12345)


def override_user(user):
    async def dependency():
        return user

    return dependency


def override_session(session):
    async def dependency():
        yield session

    return dependency


def apply_overrides(user, session) -> None:
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)


def clear_overrides() -> None:
    app.dependency_overrides.clear()


def make_category(user_id):
    return SimpleNamespace(
        id=uuid4(),
        user_id=user_id,
        kind="expense",
        name="Food",
        color="#22c55e",
        icon="utensils",
    )


def test_list_categories_returns_only_current_users_categories(user) -> None:
    category = make_category(user.id)
    session = FakeSession(items=[category])
    apply_overrides(user, session)

    try:
        response = client.get("/api/v1/categories")
    finally:
        clear_overrides()

    assert response.status_code == 200
    assert response.json()[0]["name"] == "Food"
    assert user.id in session.statement.compile().params.values()


def test_list_categories_filters_by_kind(user) -> None:
    session = FakeSession()
    apply_overrides(user, session)

    try:
        response = client.get("/api/v1/categories?kind=income")
    finally:
        clear_overrides()

    assert response.status_code == 200
    parameters = session.statement.compile().params.values()
    assert user.id in parameters
    assert "income" in parameters


def test_list_categories_rejects_invalid_kind(user) -> None:
    apply_overrides(user, FakeSession())

    try:
        response = client.get("/api/v1/categories?kind=transfer")
    finally:
        clear_overrides()

    assert response.status_code == 422


def test_create_category_persists_category(user) -> None:
    session = FakeSession(scalar_results=[None])
    apply_overrides(user, session)

    try:
        response = client.post(
            "/api/v1/categories",
            json={
                "kind": "expense",
                "name": "  Food  ",
                "color": "#22c55e",
                "icon": "utensils",
            },
        )
    finally:
        clear_overrides()

    assert response.status_code == 201
    assert response.json()["name"] == "Food"
    assert session.added.user_id == user.id
    assert session.added.kind == "expense"
    assert session.committed is True


def test_create_category_rejects_duplicate_name_and_kind(user) -> None:
    session = FakeSession(scalar_results=[uuid4()])
    apply_overrides(user, session)

    try:
        response = client.post(
            "/api/v1/categories",
            json={"kind": "expense", "name": "Food"},
        )
    finally:
        clear_overrides()

    assert response.status_code == 409
    assert session.added is None
    assert session.committed is False


@pytest.mark.parametrize(
    "payload",
    [
        {"kind": "transfer", "name": "Transfer"},
        {"kind": "expense", "name": "   "},
        {"kind": "expense", "name": "x" * 81},
        {"kind": "expense", "name": "Food", "color": "green"},
        {"kind": "expense", "name": "Food", "color": "#123"},
        {"kind": "expense"},
    ],
)
def test_create_category_rejects_invalid_payload(payload: dict[str, str], user) -> None:
    apply_overrides(user, FakeSession())

    try:
        response = client.post("/api/v1/categories", json=payload)
    finally:
        clear_overrides()

    assert response.status_code == 422


def test_update_category_changes_only_supplied_fields(user) -> None:
    category = make_category(user.id)
    session = FakeSession(scalar_results=[category])
    apply_overrides(user, session)

    try:
        response = client.patch(
            f"/api/v1/categories/{category.id}",
            json={"name": "Groceries"},
        )
    finally:
        clear_overrides()

    assert response.status_code == 200
    assert response.json()["name"] == "Groceries"
    assert response.json()["color"] == "#22c55e"
    assert session.committed is True


def test_update_category_rejects_duplicate_name(user) -> None:
    category = make_category(user.id)
    session = FakeSession(scalar_results=[category, uuid4()])
    apply_overrides(user, session)

    try:
        response = client.patch(
            f"/api/v1/categories/{category.id}",
            json={"name": "Transport"},
        )
    finally:
        clear_overrides()

    assert response.status_code == 409
    assert category.name == "Food"
    assert session.committed is False


def test_update_category_returns_not_found_for_another_user(user) -> None:
    session = FakeSession(scalar_results=[None])
    apply_overrides(user, session)

    try:
        response = client.patch(
            f"/api/v1/categories/{uuid4()}",
            json={"name": "New name"},
        )
    finally:
        clear_overrides()

    assert response.status_code == 404


@pytest.mark.parametrize("payload", [{}, {"name": None}, {"name": "  "}, {"color": None}])
def test_update_category_rejects_invalid_payload(payload: dict[str, object], user) -> None:
    apply_overrides(user, FakeSession())

    try:
        response = client.patch(f"/api/v1/categories/{uuid4()}", json=payload)
    finally:
        clear_overrides()

    assert response.status_code == 422


def test_delete_category_returns_no_content(user) -> None:
    category = make_category(user.id)
    session = FakeSession(scalar_results=[category, None])
    apply_overrides(user, session)

    try:
        response = client.delete(f"/api/v1/categories/{category.id}")
    finally:
        clear_overrides()

    assert response.status_code == 204
    assert response.content == b""
    assert session.deleted is category
    assert session.committed is True


def test_delete_category_returns_not_found_for_another_user(user) -> None:
    session = FakeSession(scalar_results=[None])
    apply_overrides(user, session)

    try:
        response = client.delete(f"/api/v1/categories/{uuid4()}")
    finally:
        clear_overrides()

    assert response.status_code == 404
    assert session.deleted is None
    assert session.committed is False



def test_delete_category_returns_conflict_when_used_by_transaction(user) -> None:
    category = make_category(user.id)
    session = FakeSession(scalar_results=[category, uuid4()])
    apply_overrides(user, session)

    try:
        response = client.delete(f"/api/v1/categories/{category.id}")
    finally:
        clear_overrides()

    assert response.status_code == 409
    assert session.deleted is None
    assert session.committed is False
