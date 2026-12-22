"""Pagination and sorting from query parameters (conventions.md §4).

``?page=2&per_page=20`` (defaults 1 and 20, at most 100) and ``?sort=name`` / ``?sort=-created_at``.
Invalid values give ``422 VALIDATION_ERROR`` with ``details`` instead of being silently corrected.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any, Final, TypedDict

from sqlalchemy import Select

from app.common.errors import ValidationFailed
from app.extensions import db

DEFAULT_PAGE: Final = 1
DEFAULT_PER_PAGE: Final = 20
MAX_PER_PAGE: Final = 100
# Upper bound for ``page`` so the SQL OFFSET can never overflow; far beyond any real list in this project.
MAX_PAGE: Final = 100_000
DESCENDING_PREFIX: Final = "-"


class PageMeta(TypedDict):
    page: int
    per_page: int
    total: int
    pages: int


@dataclass(frozen=True, slots=True)
class PageParams:
    page: int = DEFAULT_PAGE
    per_page: int = DEFAULT_PER_PAGE


@dataclass(frozen=True, slots=True)
class SortSpec:
    field: str
    descending: bool


def _validation_error(field: str, message: str) -> ValidationFailed:
    return ValidationFailed(details={field: [message]})


def _positive_int(args: Mapping[str, str], name: str, default: int, maximum: int | None = None) -> int:
    raw = args.get(name)
    if raw is None or raw == "":
        return default
    # isascii() as well: str.isdigit() also accepts characters such as "²" that int() rejects.
    if not (raw.isascii() and raw.isdigit()):
        raise _validation_error(name, "Must be a positive whole number.")
    # Leading zeros off and the length checked before int(): int() refuses strings over 4300 digits (Python 3.12)
    # and would turn a 422 into a 500.
    digits = raw.lstrip("0") or "0"
    if maximum is not None and len(digits) > len(str(maximum)):
        raise _validation_error(name, f"Must be at most {maximum}.")
    value = int(digits)
    if value < 1:
        raise _validation_error(name, "Must be a positive whole number.")
    if maximum is not None and value > maximum:
        raise _validation_error(name, f"Must be at most {maximum}.")
    return value


def parse_page_params(args: Mapping[str, str]) -> PageParams:
    """Read ``page`` and ``per_page`` from query args (``request.args``).

    Raises:
        ValidationFailed: a value is not a positive whole number, ``page`` is above ``MAX_PAGE`` or ``per_page`` is
            above ``MAX_PER_PAGE``.
    """
    return PageParams(
        page=_positive_int(args, "page", DEFAULT_PAGE, MAX_PAGE),
        per_page=_positive_int(args, "per_page", DEFAULT_PER_PAGE, MAX_PER_PAGE),
    )


def parse_sort(args: Mapping[str, str], allowed: Collection[str], default: str) -> SortSpec:
    """Read ``sort`` (``field`` or ``-field``) and check it against the fields a module allows.

    Args:
        args: query args.
        allowed: field names the endpoint can sort by.
        default: used when ``sort`` is missing, in the same ``field`` / ``-field`` form.

    Raises:
        ValidationFailed: unknown field.
    """
    raw = args.get("sort") or default
    descending = raw.startswith(DESCENDING_PREFIX)
    field = raw.removeprefix(DESCENDING_PREFIX)
    if field not in allowed:
        raise _validation_error("sort", f"Must be one of: {', '.join(sorted(allowed))} (prefix '-' for descending).")
    return SortSpec(field=field, descending=descending)


def paginate(statement: Select[Any], params: PageParams) -> tuple[list[Any], PageMeta]:
    """Run ``statement`` for one page and return the rows with the ``meta`` object of the list envelope.

    A page past the end returns an empty list (not 404), with the real ``total`` and ``pages``.
    """
    page = db.paginate(
        statement,
        page=params.page,
        per_page=params.per_page,
        max_per_page=MAX_PER_PAGE,
        error_out=False,
        count=True,
    )
    meta: PageMeta = {
        "page": params.page,
        "per_page": params.per_page,
        "total": page.total or 0,
        "pages": page.pages,
    }
    return list(page.items), meta
