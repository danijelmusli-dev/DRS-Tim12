"""Authentication services (docs/contracts/module-interfaces.md, C1).

STUB (T-0.7): both functions fail closed, so nothing is authenticated until the login flow exists (T-1.2). Other
modules test their endpoints by patching ``app.auth.decorators.authenticate_request``; its signature stays.
"""

import logging

from app.auth.types import AuthenticatedUser
from app.common.errors import Unauthorized

logger = logging.getLogger(__name__)


def authenticate_request() -> AuthenticatedUser:
    """Authenticate the current request from its ``Authorization: Bearer`` header.

    Raises:
        Unauthorized: any token problem or an unknown user (always, until T-1.2).
        ServiceUnavailable: Redis or the database is unreachable (T-1.2).
    """
    logger.debug("auth stub: request rejected, authentication is not implemented yet")
    raise Unauthorized


def verify_socket_token(token: str | None) -> AuthenticatedUser | None:
    """Same checks as ``authenticate_request`` for the Socket.IO handshake; ``None`` means refuse the connection."""
    logger.debug("auth stub: socket token rejected, authentication is not implemented yet")
    return None
