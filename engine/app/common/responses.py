"""Success envelope (conventions.md §2): ``{"data": ...}``, plus ``"meta"`` for paginated lists."""

from typing import Any

from flask import Response, jsonify

from app.common.pagination import PageMeta


def success(data: Any, status: int = 200) -> tuple[Response, int]:
    """``{"data": data}`` with ``status`` (200 read or update, 201 created, 202 job accepted)."""
    return jsonify({"data": data}), status


def created(data: Any) -> tuple[Response, int]:
    """``201`` with the created resource."""
    return success(data, 201)


def accepted(data: Any) -> tuple[Response, int]:
    """``202`` for a background job that was queued (e.g. the PDF report)."""
    return success(data, 202)


def success_list(items: list[Any], meta: PageMeta) -> tuple[Response, int]:
    """``{"data": [...], "meta": {"page", "per_page", "total", "pages"}}`` with 200."""
    return jsonify({"data": items, "meta": meta}), 200


def no_content() -> tuple[str, int]:
    """``204`` with an empty body (successful delete)."""
    return "", 204
