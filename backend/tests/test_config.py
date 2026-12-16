from app.core.config import Settings, get_settings


def test_settings_use_safe_defaults(monkeypatch) -> None:
    for name in (
        "APP_NAME",
        "APP_ENV",
        "DEBUG",
        "API_V1_PREFIX",
        "DATABASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = Settings(_env_file=None)

    assert settings.app_name == "MoneyMind API"
    assert settings.app_env == "development"
    assert settings.debug is False
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.database_url == (
        "postgresql+asyncpg://moneymind:moneymind@localhost:5432/moneymind"
    )


def test_settings_read_environment_variables(monkeypatch) -> None:
    monkeypatch.setenv("APP_NAME", "MoneyMind Test")
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("API_V1_PREFIX", "/api")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")

    settings = Settings(_env_file=None)

    assert settings.app_name == "MoneyMind Test"
    assert settings.app_env == "testing"
    assert settings.debug is True
    assert settings.api_v1_prefix == "/api"
    assert settings.database_url == "postgresql+asyncpg://test:test@localhost/test"


def test_settings_ignore_unknown_environment_values(monkeypatch) -> None:
    monkeypatch.setenv("UNRECOGNIZED_SETTING", "ignored")

    settings = Settings(_env_file=None)

    assert settings.app_name == "MoneyMind API"


def test_get_settings_caches_instance_and_can_be_refreshed(monkeypatch) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("APP_NAME", "First")

    first = get_settings()
    monkeypatch.setenv("APP_NAME", "Second")
    cached = get_settings()

    assert first is cached
    assert cached.app_name == "First"

    get_settings.cache_clear()
    refreshed = get_settings()

    assert refreshed is not first
    assert refreshed.app_name == "Second"
    get_settings.cache_clear()
