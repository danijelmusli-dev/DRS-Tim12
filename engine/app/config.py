"""Engine settings, read only from environment variables (REQ-66, conventions.md §8).

``load_settings`` validates everything up front, so the app refuses to start with a missing or unsafe value instead of
failing later on the first request. Secrets and addresses have no default in code; the other values default to what
``docs/contracts/module-interfaces.md`` (section C4, "Configuration") lists.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from email.utils import parseaddr
from pathlib import Path
from typing import Any, Final

REQUIRED_VARIABLES: Final = ("DATABASE_URL", "REDIS_URL", "JWT_SECRET_KEY", "CORS_ORIGINS")

# PyJWT warns about HMAC keys shorter than 32 bytes (RFC 7518 §3.2); a short key is rejected outright.
MIN_JWT_SECRET_LENGTH: Final = 32
POSTGRES_SCHEMES: Final = ("postgresql+psycopg://", "postgresql://", "postgres://")
SQLALCHEMY_POSTGRES_SCHEME: Final = "postgresql+psycopg://"
SOCKETIO_ASYNC_MODES: Final = frozenset({"gevent", "threading"})
LOG_LEVELS: Final = frozenset({"DEBUG", "INFO", "WARNING", "ERROR"})
SECURITY_NONE: Final = "none"
SMTP_SECURITY_MODES: Final = frozenset({"starttls", "ssl", SECURITY_NONE})
MAX_PORT: Final = 65535
# Per socket operation (connect, each answer), not for the whole send: kept well below the 60 s RQ job timeout
# (conventions §6) so a stalled SMTP server fails the job instead of holding the worker.
MAX_SMTP_TIMEOUT_S: Final = 30
BUNDLED_PDF_FONT_DIR: Final = Path(__file__).resolve().parent / "reports" / "fonts"

# Largest accepted request body. Images are limited to 5 MB by C1's upload service (conventions §3, 413); the extra
# megabyte leaves room for the multipart envelope and the other form fields.
MAX_CONTENT_LENGTH_BYTES: Final = 6 * 1024 * 1024
# A PostgreSQL that accepts connections but never answers must give a quick 503, not a hanging request.
DATABASE_CONNECT_TIMEOUT_S: Final = 5

DEFAULTS: Final[Mapping[str, str]] = {
    "JWT_ACCESS_TOKEN_EXPIRES": "3600",
    "WEATHER_API_URL": "https://api.open-meteo.com/v1/forecast",
    "WEATHER_TIMEOUT_S": "5",
    "WEATHER_FRESH_TTL_S": "1800",
    "WEATHER_STALE_TTL_S": "21600",
    "BREAKER_FAILURE_THRESHOLD": "5",
    "BREAKER_OPEN_S": "60",
    "STORM_INTERVAL_MIN": "30",
    "STORM_WIND_KMH": "60",
    "STORM_PRECIP_MM_H": "10",
    "REPORT_TTL_HOURS": "24",
    "PDF_FONT_DIR": str(BUNDLED_PDF_FONT_DIR),
    "SOCKETIO_ASYNC_MODE": "gevent",
    "LOG_LEVEL": "INFO",
    "SMTP_PORT": "587",
    "SMTP_SECURITY": "starttls",
    "SMTP_TIMEOUT_S": "10",
}


class ConfigError(RuntimeError):
    """One or more environment variables are missing or invalid. The message lists every problem."""


@dataclass(frozen=True, slots=True)
class MailSettings:
    """SMTP connection and sender address (REQ-18, REQ-53, decision O4). ``password`` never appears in ``repr``."""

    host: str
    port: int
    username: str
    password: str = field(repr=False)
    sender: str
    security: str
    timeout_s: int


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str
    redis_url: str
    jwt_secret_key: str
    cors_origins: tuple[str, ...]
    jwt_access_token_expires_s: int
    weather_api_url: str
    weather_timeout_s: int
    weather_fresh_ttl_s: int
    weather_stale_ttl_s: int
    breaker_failure_threshold: int
    breaker_open_s: int
    storm_interval_min: int
    storm_wind_kmh: int
    storm_precip_mm_h: int
    report_ttl_hours: int
    pdf_font_dir: Path
    socketio_async_mode: str
    log_level: str
    mail: MailSettings | None  # None: no SMTP_HOST, so no email is sent

    def to_flask_config(self) -> dict[str, Any]:
        """Flask and extension settings derived from this object (``app.config`` keys)."""
        return {
            "SQLALCHEMY_DATABASE_URI": self.database_url,
            "SQLALCHEMY_ENGINE_OPTIONS": {
                "pool_pre_ping": True,
                "connect_args": {"connect_timeout": DATABASE_CONNECT_TIMEOUT_S},
            },
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
            "JWT_SECRET_KEY": self.jwt_secret_key,
            "JWT_ACCESS_TOKEN_EXPIRES": self.jwt_access_token_expires_s,
            "JWT_TOKEN_LOCATION": ["headers"],
            "MAX_CONTENT_LENGTH": MAX_CONTENT_LENGTH_BYTES,
            "JSON_SORT_KEYS": False,
            "REDIS_URL": self.redis_url,
            "CORS_ORIGINS": list(self.cors_origins),
            "WEATHER_API_URL": self.weather_api_url,
            "WEATHER_TIMEOUT_S": self.weather_timeout_s,
            "WEATHER_FRESH_TTL_S": self.weather_fresh_ttl_s,
            "WEATHER_STALE_TTL_S": self.weather_stale_ttl_s,
            "BREAKER_FAILURE_THRESHOLD": self.breaker_failure_threshold,
            "BREAKER_OPEN_S": self.breaker_open_s,
            "STORM_INTERVAL_MIN": self.storm_interval_min,
            "STORM_WIND_KMH": self.storm_wind_kmh,
            "STORM_PRECIP_MM_H": self.storm_precip_mm_h,
            "REPORT_TTL_HOURS": self.report_ttl_hours,
            "PDF_FONT_DIR": str(self.pdf_font_dir),
            "MAIL_ENABLED": self.mail is not None,  # only the flag: the SMTP password is no app.config key of its own
        }


class _Reader:
    """Collects every problem instead of stopping at the first one, so one start shows the whole list."""

    def __init__(self, env: Mapping[str, str]) -> None:
        self._env = env
        self.errors: list[str] = []

    def raw(self, name: str) -> str:
        value = self._env.get(name, "").strip()
        if value:
            return value
        if name in DEFAULTS:
            return DEFAULTS[name]
        self.errors.append(f"{name} is required")
        return ""

    def optional(self, name: str, *, strip: bool = True) -> str:
        """The value (trimmed unless ``strip`` is off, as for a password), ``""`` when it is not set and has no default."""
        value = self._env.get(name, "")
        return (value.strip() if strip else value) or DEFAULTS.get(name, "")

    def positive_int(self, name: str) -> int:
        value = self.raw(name)
        if not value:
            return 0
        try:
            number = int(value)
        except ValueError:
            self.errors.append(f"{name} must be a whole number, got {value!r}")
            return 0
        if number < 1:
            self.errors.append(f"{name} must be at least 1, got {number}")
        return number

    def choice(self, name: str, allowed: frozenset[str], *, upper: bool = False) -> str:
        value = self.raw(name)
        value = value.upper() if upper else value
        if value and value not in allowed:
            self.errors.append(f"{name} must be one of {', '.join(sorted(allowed))}, got {value!r}")
        return value


def _database_url(reader: _Reader) -> str:
    url = reader.raw("DATABASE_URL")
    if not url:
        return url
    for scheme in POSTGRES_SCHEMES:
        if url.startswith(scheme):
            return SQLALCHEMY_POSTGRES_SCHEME + url.removeprefix(scheme)
    # REQ-71: PostgreSQL only, SQLite is forbidden everywhere (tests included).
    reader.errors.append("DATABASE_URL must be a PostgreSQL URL (postgresql://...)")
    return url


def _redis_url(reader: _Reader) -> str:
    url = reader.raw("REDIS_URL")
    if url and not url.startswith(("redis://", "rediss://")):
        reader.errors.append("REDIS_URL must start with redis:// or rediss://")
    return url


def _jwt_secret(reader: _Reader) -> str:
    secret = reader.raw("JWT_SECRET_KEY")
    if secret and len(secret) < MIN_JWT_SECRET_LENGTH:
        reader.errors.append(f"JWT_SECRET_KEY must be at least {MIN_JWT_SECRET_LENGTH} characters")
    return secret


def _cors_origins(reader: _Reader) -> tuple[str, ...]:
    raw = reader.raw("CORS_ORIGINS")
    origins = tuple(origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip())
    if raw and not origins:
        reader.errors.append("CORS_ORIGINS must list at least one origin")
    for origin in origins:
        # REQ-67: only the client's URL. A wildcard would let any site call the API with a stolen token.
        if origin == "*" or not origin.startswith(("http://", "https://")):
            reader.errors.append(f"CORS_ORIGINS entries must be http(s) URLs, got {origin!r}")
    return origins


def _smtp_sender(reader: _Reader) -> str:
    sender = reader.raw("SMTP_FROM")
    # A bare address (no display name, no line breaks): the sender name is added where the message is built.
    address = parseaddr(sender)[1]
    if sender and (address != sender or "@" not in address):
        reader.errors.append("SMTP_FROM must be an email address, e.g. noreply@example.com")
    return sender


def _mail_settings(reader: _Reader) -> MailSettings | None:
    """SMTP settings, or ``None`` when ``SMTP_HOST`` is empty (email switched off). Values are never echoed."""
    host = reader.optional("SMTP_HOST")
    if not host:
        return None
    username = reader.optional("SMTP_USERNAME")
    password = reader.optional("SMTP_PASSWORD", strip=False)
    if bool(username) != bool(password):
        reader.errors.append("SMTP_USERNAME and SMTP_PASSWORD must be set together")
    if not (username.isascii() and password.isascii()):
        reader.errors.append("SMTP_USERNAME and SMTP_PASSWORD must contain only ASCII characters")
    port = reader.positive_int("SMTP_PORT")
    if port > MAX_PORT:
        reader.errors.append(f"SMTP_PORT must be at most {MAX_PORT}, got {port}")
    timeout_s = reader.positive_int("SMTP_TIMEOUT_S")
    if timeout_s > MAX_SMTP_TIMEOUT_S:
        reader.errors.append(f"SMTP_TIMEOUT_S must be at most {MAX_SMTP_TIMEOUT_S}, got {timeout_s}")
    security = reader.choice("SMTP_SECURITY", SMTP_SECURITY_MODES)
    if security == SECURITY_NONE and username:
        reader.errors.append("SMTP_SECURITY=none would send the SMTP login unencrypted; use starttls or ssl")
    return MailSettings(
        host=host,
        port=port,
        username=username,
        password=password,
        sender=_smtp_sender(reader),
        security=security,
        timeout_s=timeout_s,
    )


def load_settings(env: Mapping[str, str]) -> Settings:
    """Build ``Settings`` from an environment mapping (normally ``os.environ``).

    Raises:
        ConfigError: listing every missing or invalid variable.
    """
    reader = _Reader(env)
    settings = Settings(
        database_url=_database_url(reader),
        redis_url=_redis_url(reader),
        jwt_secret_key=_jwt_secret(reader),
        cors_origins=_cors_origins(reader),
        jwt_access_token_expires_s=reader.positive_int("JWT_ACCESS_TOKEN_EXPIRES"),
        weather_api_url=reader.raw("WEATHER_API_URL"),
        weather_timeout_s=reader.positive_int("WEATHER_TIMEOUT_S"),
        weather_fresh_ttl_s=reader.positive_int("WEATHER_FRESH_TTL_S"),
        weather_stale_ttl_s=reader.positive_int("WEATHER_STALE_TTL_S"),
        breaker_failure_threshold=reader.positive_int("BREAKER_FAILURE_THRESHOLD"),
        breaker_open_s=reader.positive_int("BREAKER_OPEN_S"),
        storm_interval_min=reader.positive_int("STORM_INTERVAL_MIN"),
        storm_wind_kmh=reader.positive_int("STORM_WIND_KMH"),
        storm_precip_mm_h=reader.positive_int("STORM_PRECIP_MM_H"),
        report_ttl_hours=reader.positive_int("REPORT_TTL_HOURS"),
        pdf_font_dir=Path(reader.raw("PDF_FONT_DIR")),
        socketio_async_mode=reader.choice("SOCKETIO_ASYNC_MODE", SOCKETIO_ASYNC_MODES),
        log_level=reader.choice("LOG_LEVEL", LOG_LEVELS, upper=True),
        mail=_mail_settings(reader),
    )
    if not settings.pdf_font_dir.is_dir():
        reader.errors.append(f"PDF_FONT_DIR must be an existing directory, got {str(settings.pdf_font_dir)!r}")
    if settings.weather_stale_ttl_s and settings.weather_stale_ttl_s < settings.weather_fresh_ttl_s:
        reader.errors.append("WEATHER_STALE_TTL_S must not be shorter than WEATHER_FRESH_TTL_S")
    if reader.errors:
        raise ConfigError("Invalid configuration: " + "; ".join(reader.errors))
    return settings
