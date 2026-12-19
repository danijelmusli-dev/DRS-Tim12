"""Redis access for every module (docs/contracts/module-interfaces.md, C4 ``get_redis``; conventions.md §7).

``create_app`` calls ``init_redis(REDIS_URL)``; the clients are created lazily on first use, one connection pool per
process. Nobody creates their own Redis client.
"""

import threading
from typing import Final

import redis

# Short timeouts: a Redis outage must turn into a quick 503 or a skipped cycle, not a hanging request.
SOCKET_TIMEOUT_S: Final = 2.0
HEALTH_CHECK_INTERVAL_S: Final = 30

_lock = threading.Lock()
_url: str | None = None
_text_client: "redis.Redis | None" = None
_bytes_client: "redis.Redis | None" = None


def init_redis(url: str) -> None:
    """Remember the Redis URL and drop clients made for a previous URL. Called by ``create_app``."""
    global _url, _text_client, _bytes_client
    with _lock:
        if url != _url:
            _url = url
            _text_client = None
            _bytes_client = None


def _new_client(*, decode_responses: bool) -> "redis.Redis":
    if _url is None:
        raise RuntimeError("Redis is not initialised: create the app (app.factory.create_app) first")
    return redis.Redis.from_url(
        _url,
        decode_responses=decode_responses,
        socket_connect_timeout=SOCKET_TIMEOUT_S,
        socket_timeout=SOCKET_TIMEOUT_S,
        health_check_interval=HEALTH_CHECK_INTERVAL_S,
    )


def get_redis() -> "redis.Redis":
    """Return the process-wide Redis client for ``REDIS_URL`` (values are ``str``, ``decode_responses=True``).

    Raises:
        RuntimeError: called before ``create_app`` (programming error).
        Nothing else on creation: no connection is opened here. ``redis.exceptions.ConnectionError`` /
        ``TimeoutError`` come from the first command when Redis is down; the API maps them to
        ``503 SERVICE_UNAVAILABLE`` (conventions §3), workers skip or retry.
    """
    global _text_client
    with _lock:
        if _text_client is None:
            _text_client = _new_client(decode_responses=True)
        return _text_client


def get_binary_redis() -> "redis.Redis":
    """Client with ``decode_responses=False``, for libraries that store bytes (RQ). Use ``get_redis`` otherwise."""
    global _bytes_client
    with _lock:
        if _bytes_client is None:
            _bytes_client = _new_client(decode_responses=False)
        return _bytes_client
