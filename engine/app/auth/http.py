"""HTTP helpers shared by the routes of the identity modules (auth, users)."""

from typing import Any

from flask import Response, request

from app.common.errors import BadRequest


def no_store(response: Response) -> Response:
    """``after_request`` hook: tokens and personal data must not be kept by a browser or proxy cache."""
    response.headers["Cache-Control"] = "no-store"
    return response


def json_object() -> dict[str, Any]:
    """The JSON body as an object. ``force`` ignores the Content-Type, so a wrong header still gets a 400, not a 415."""
    try:
        body = request.get_json(force=True, silent=True)
    except RecursionError:  # deeply nested arrays or objects inside the size limit
        body = None
    if not isinstance(body, dict):
        raise BadRequest("The request body must be a JSON object.")
    return body
