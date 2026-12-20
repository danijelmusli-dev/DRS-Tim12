"""Settings from environment variables (REQ-66, REQ-67, REQ-71; T-0.3 acceptance)."""

from pathlib import Path

import pytest

from app.config import (
    BUNDLED_PDF_FONT_DIR,
    DEFAULTS,
    REQUIRED_VARIABLES,
    ConfigError,
    load_settings,
)

ENV_EXAMPLE = Path(__file__).resolve().parents[3] / ".env.example"


def test_valid_environment_gives_settings(unit_env: dict[str, str]) -> None:
    settings = load_settings(unit_env)

    assert settings.database_url == "postgresql+psycopg://test@127.0.0.1:1/unused"
    assert settings.redis_url == "redis://127.0.0.1:1/0"
    assert settings.cors_origins == ("http://localhost:5173",)


@pytest.mark.parametrize("name", REQUIRED_VARIABLES)
def test_each_required_variable_is_enforced(unit_env: dict[str, str], name: str) -> None:
    del unit_env[name]

    with pytest.raises(ConfigError, match=f"{name} is required"):
        load_settings(unit_env)


def test_blank_required_variable_counts_as_missing(unit_env: dict[str, str]) -> None:
    unit_env["JWT_SECRET_KEY"] = "   "

    with pytest.raises(ConfigError, match="JWT_SECRET_KEY is required"):
        load_settings(unit_env)


def test_every_problem_is_reported_at_once() -> None:
    with pytest.raises(ConfigError) as error:
        load_settings({})

    for name in REQUIRED_VARIABLES:
        assert f"{name} is required" in str(error.value)


@pytest.mark.parametrize(
    "url",
    ["postgresql://u@h:5432/d", "postgres://u@h:5432/d", "postgresql+psycopg://u@h:5432/d"],
)
def test_postgres_urls_use_the_psycopg_driver(unit_env: dict[str, str], url: str) -> None:
    unit_env["DATABASE_URL"] = url

    assert load_settings(unit_env).database_url == "postgresql+psycopg://u@h:5432/d"


@pytest.mark.parametrize("url", ["sqlite:///drs.db", "sqlite://", "mysql://u@h/d"])
def test_non_postgres_database_is_rejected(unit_env: dict[str, str], url: str) -> None:
    unit_env["DATABASE_URL"] = url

    with pytest.raises(ConfigError, match="PostgreSQL"):
        load_settings(unit_env)


def test_redis_url_scheme_is_checked(unit_env: dict[str, str]) -> None:
    unit_env["REDIS_URL"] = "localhost:6379"

    with pytest.raises(ConfigError, match="REDIS_URL"):
        load_settings(unit_env)


def test_short_jwt_secret_is_rejected(unit_env: dict[str, str]) -> None:
    unit_env["JWT_SECRET_KEY"] = "x" * 31

    with pytest.raises(ConfigError, match="at least 32 characters"):
        load_settings(unit_env)


@pytest.mark.parametrize("origins", ["*", "localhost:5173", "http://ok.example, *"])
def test_cors_allows_only_explicit_http_origins(unit_env: dict[str, str], origins: str) -> None:
    unit_env["CORS_ORIGINS"] = origins

    with pytest.raises(ConfigError, match="CORS_ORIGINS"):
        load_settings(unit_env)


def test_several_cors_origins_are_split_and_trimmed(unit_env: dict[str, str]) -> None:
    unit_env["CORS_ORIGINS"] = " http://192.168.1.10:8080/ ,http://localhost:5173"

    assert load_settings(unit_env).cors_origins == ("http://192.168.1.10:8080", "http://localhost:5173")


def test_defaults_match_the_c4_contract(unit_env: dict[str, str]) -> None:
    settings = load_settings(unit_env)

    assert settings.jwt_access_token_expires_s == 3600
    assert settings.weather_timeout_s == 5
    assert settings.weather_fresh_ttl_s == 1800  # 30 min, REQ-38
    assert settings.weather_stale_ttl_s == 21600  # 6 h, REQ-39
    assert settings.breaker_failure_threshold == 5
    assert settings.breaker_open_s == 60
    assert settings.storm_interval_min == 30
    assert settings.storm_wind_kmh == 60
    assert settings.storm_precip_mm_h == 10
    assert settings.report_ttl_hours == 24
    assert settings.pdf_font_dir == BUNDLED_PDF_FONT_DIR
    assert settings.socketio_async_mode == "threading"
    assert settings.log_level == "INFO"


def test_database_connections_time_out(unit_env: dict[str, str]) -> None:
    options = load_settings(unit_env).to_flask_config()["SQLALCHEMY_ENGINE_OPTIONS"]

    assert options["pool_pre_ping"] is True
    assert options["connect_args"] == {"connect_timeout": 5}


def test_missing_font_dir_is_rejected(unit_env: dict[str, str], tmp_path: Path) -> None:
    unit_env["PDF_FONT_DIR"] = str(tmp_path / "missing")

    with pytest.raises(ConfigError, match="PDF_FONT_DIR"):
        load_settings(unit_env)


def test_bundled_font_dir_holds_the_report_fonts() -> None:
    assert (BUNDLED_PDF_FONT_DIR / "DejaVuSans.ttf").is_file()
    assert (BUNDLED_PDF_FONT_DIR / "DejaVuSans-Bold.ttf").is_file()


@pytest.mark.parametrize("value", ["0", "-5", "abc", "1.5"])
def test_numbers_must_be_positive_whole_numbers(unit_env: dict[str, str], value: str) -> None:
    unit_env["BREAKER_OPEN_S"] = value

    with pytest.raises(ConfigError, match="BREAKER_OPEN_S"):
        load_settings(unit_env)


def test_stale_ttl_cannot_be_shorter_than_fresh_ttl(unit_env: dict[str, str]) -> None:
    unit_env["WEATHER_FRESH_TTL_S"] = "600"
    unit_env["WEATHER_STALE_TTL_S"] = "300"

    with pytest.raises(ConfigError, match="WEATHER_STALE_TTL_S"):
        load_settings(unit_env)


@pytest.mark.parametrize(("name", "value"), [("SOCKETIO_ASYNC_MODE", "eventlet"), ("LOG_LEVEL", "LOUD")])
def test_choices_are_checked(unit_env: dict[str, str], name: str, value: str) -> None:
    unit_env[name] = value

    with pytest.raises(ConfigError, match=name):
        load_settings(unit_env)


def test_log_level_is_case_insensitive(unit_env: dict[str, str]) -> None:
    unit_env["LOG_LEVEL"] = "debug"

    assert load_settings(unit_env).log_level == "DEBUG"


def test_env_example_lists_every_variable_without_secret_values() -> None:
    lines = [line for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")]
    values = dict(line.split("=", 1) for line in lines)

    for name in (*REQUIRED_VARIABLES, *DEFAULTS):
        assert name in values, f"{name} missing from .env.example"
    for name in (*REQUIRED_VARIABLES, "POSTGRES_PASSWORD"):
        assert values[name] == "", f"{name} must be empty in .env.example"
