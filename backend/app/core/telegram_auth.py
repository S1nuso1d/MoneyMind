import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from fastapi import HTTPException, status


def validate_telegram_init_data(
    init_data: str,
    bot_token: str,
    *,
    max_age_seconds: int = 86_400,
    now: int | None = None,
) -> dict[str, object]:
    """Validate Telegram Mini App initData and return its decoded user payload."""
    if not init_data or not bot_token:
        raise ValueError("Telegram initData and bot token are required.")

    pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Telegram initData contains duplicate fields.")

    received_hash = data.pop("hash", None)
    if not received_hash:
        raise ValueError("Telegram initData hash is missing.")

    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(data.items())
    )
    secret_key = hmac.new(
        b"WebAppData",
        bot_token.encode(),
        hashlib.sha256,
    ).digest()
    expected_hash = hmac.new(
        secret_key,
        data_check_string.encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        raise ValueError("Telegram initData signature is invalid.")

    try:
        auth_date = int(data["auth_date"])
        user = json.loads(data["user"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("Telegram initData payload is malformed.") from exc

    current_time = int(time.time()) if now is None else now
    age = current_time - auth_date
    if age < -60 or age > max_age_seconds:
        raise ValueError("Telegram initData has expired or is not yet valid.")
    if not isinstance(user, dict) or not isinstance(user.get("id"), int):
        raise ValueError("Telegram user information is missing.")

    return user


def unauthorized_init_data() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="A valid Telegram Mini App initData header is required.",
        headers={"WWW-Authenticate": "Telegram"},
    )
