"""Test-only web server: the real app and handlers, by default with C1's token check replaced by a simple fake.

Run as a separate process by the integration tests: ``python -m tests.realtime.realtime_server <port>``. With
``--real-auth`` after the port the real ``verify_socket_token`` stays. Otherwise tokens look like
``test:<user id>:<role>``: a token is rejected while ``revoked:<token>`` exists in Redis, and ``unavailable`` makes the
check raise ``ServiceUnavailable``.
"""

from gevent import monkey

monkey.patch_all()

import sys  # noqa: E402

from app.auth.types import AuthenticatedUser  # noqa: E402
from app.common.errors import ServiceUnavailable  # noqa: E402
from app.extensions import socketio  # noqa: E402
from app.factory import create_app  # noqa: E402
from app.infra.redis import get_redis  # noqa: E402
from app.realtime import handlers  # noqa: E402
from app.realtime.emit import disconnect_user  # noqa: E402

REAL_AUTH_FLAG = "--real-auth"


def fake_verify_socket_token(token: str | None) -> AuthenticatedUser | None:
    if token == "unavailable":
        raise ServiceUnavailable
    parts = (token or "").split(":")
    if parts[0] != "test" or get_redis().exists(f"revoked:{token}"):
        return None
    return AuthenticatedUser(id=int(parts[1]), role=parts[2])  # type: ignore[arg-type]


def main(port: int, *, real_auth: bool) -> None:
    if not real_auth:
        handlers.verify_socket_token = fake_verify_socket_token  # type: ignore[attr-defined]
    app = create_app()

    @app.post("/test/disconnect/<int:user_id>")
    def disconnect_from_the_web_process(user_id: int) -> tuple[str, int]:
        disconnect_user(user_id)
        return "", 204

    socketio.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main(int(sys.argv[1]), real_auth=REAL_AUTH_FLAG in sys.argv[2:])
