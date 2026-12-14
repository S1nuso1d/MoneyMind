import hashlib
import hmac
import json
from urllib.parse import urlencode

import pytest

from app.core.telegram_auth import validate_telegram_init_data

BOT_TOKEN = "123456:TEST_TOKEN"


def signed_init_data(*, auth_date: int = 1_700_000_000, user: object = None) -> str:
    payload = {
        "auth_date": str(auth_date),
        "query_id": "test-query",
        "user": json.dumps({"id": 12345, "first_name": "Test"} if user is None else user),
    }
    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(payload.items())
    )
    secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    payload["hash"] = hmac.new(
        secret_key, data_check_string.encode(), hashlib.sha256
    ).hexdigest()
    return urlencode(payload)


def test_validate_telegram_init_data_returns_user() -> None:
    result = validate_telegram_init_data(
        signed_init_data(),
        BOT_TOKEN,
        now=1_700_000_100,
    )

    assert result == {"id": 12345, "first_name": "Test"}


@pytest.mark.parametrize(
    ("init_data", "token", "now"),
    [
        ("", BOT_TOKEN, 1_700_000_100),
        (signed_init_data(), "", 1_700_000_100),
        ("auth_date", BOT_TOKEN, 1_700_000_100),
        ("hash=invalid", BOT_TOKEN, 1_700_000_100),
        (signed_init_data(auth_date=1_600_000_000), BOT_TOKEN, 1_700_000_100),
        (signed_init_data(auth_date=1_700_000_200), BOT_TOKEN, 1_700_000_100),
        (signed_init_data(user=[]), BOT_TOKEN, 1_700_000_100),
        (signed_init_data(user={"first_name": "No ID"}), BOT_TOKEN, 1_700_000_100),
    ],
)
def test_validate_telegram_init_data_rejects_invalid_payloads(
    init_data: str,
    token: str,
    now: int,
) -> None:
    with pytest.raises(ValueError):
        validate_telegram_init_data(init_data, token, now=now)


def test_validate_telegram_init_data_rejects_duplicate_fields() -> None:
    signed = signed_init_data()
    with pytest.raises(ValueError, match="duplicate"):
        validate_telegram_init_data(
            f"{signed}&auth_date=1700000000",
            BOT_TOKEN,
            now=1_700_000_100,
        )


def test_validate_telegram_init_data_rejects_invalid_signature() -> None:
    signed = signed_init_data().replace("Test", "Other")

    with pytest.raises(ValueError, match="signature"):
        validate_telegram_init_data(signed, BOT_TOKEN, now=1_700_000_100)


def test_validate_telegram_init_data_rejects_malformed_json() -> None:
    payload = {"auth_date": "1700000000", "user": "not-json"}
    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(payload.items())
    )
    secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    payload["hash"] = hmac.new(
        secret_key, data_check_string.encode(), hashlib.sha256
    ).hexdigest()

    with pytest.raises(ValueError, match="malformed"):
        validate_telegram_init_data(urlencode(payload), BOT_TOKEN, now=1_700_000_100)


@pytest.mark.asyncio
async def test_auth_dependency_rejects_missing_init_data(monkeypatch) -> None:
    from fastapi import HTTPException

    from app.api.dependencies import get_current_telegram_user
    from app.core.config import settings

    monkeypatch.setattr(settings, "telegram_bot_token", None)
    with pytest.raises(HTTPException) as error:
        await get_current_telegram_user(None, object())
    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_auth_dependency_rejects_invalid_init_data(monkeypatch) -> None:
    from fastapi import HTTPException
    from pydantic import SecretStr

    from app.api.dependencies import get_current_telegram_user
    from app.core.config import settings

    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(BOT_TOKEN))
    with pytest.raises(HTTPException) as error:
        await get_current_telegram_user("hash=invalid", object())
    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_auth_dependency_rejects_unregistered_user(monkeypatch) -> None:
    from fastapi import HTTPException
    from pydantic import SecretStr

    from app.api.dependencies import get_current_telegram_user
    from app.core.config import settings

    class Session:
        async def scalar(self, statement):
            return None

    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(BOT_TOKEN))
    monkeypatch.setattr("app.core.telegram_auth.time.time", lambda: 1_700_000_100)
    init_data = signed_init_data(auth_date=1_700_000_100)

    with pytest.raises(HTTPException) as error:
        await get_current_telegram_user(init_data, Session())
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_auth_dependency_returns_registered_user(monkeypatch) -> None:
    from pydantic import SecretStr

    from app.api.dependencies import get_current_telegram_user
    from app.core.config import settings

    expected_user = object()

    class Session:
        async def scalar(self, statement):
            return expected_user

    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(BOT_TOKEN))
    monkeypatch.setattr("app.core.telegram_auth.time.time", lambda: 1_700_000_100)
    init_data = signed_init_data(auth_date=1_700_000_100)

    result = await get_current_telegram_user(init_data, Session())

    assert result is expected_user
