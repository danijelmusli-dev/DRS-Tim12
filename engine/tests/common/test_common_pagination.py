"""Pagination and sorting (conventions.md §4) and the success envelope (§2)."""

from collections.abc import Iterator

import pytest
from flask import Flask
from sqlalchemy import Column, Integer, MetaData, Table, select

from app.common.errors import ValidationFailed
from app.common.pagination import (
    DEFAULT_PER_PAGE,
    MAX_PAGE,
    MAX_PER_PAGE,
    PageParams,
    SortSpec,
    paginate,
    parse_page_params,
    parse_sort,
)
from app.common.responses import accepted, created, no_content, success, success_list
from app.extensions import db


def test_defaults_when_parameters_are_missing() -> None:
    assert parse_page_params({}) == PageParams(page=1, per_page=DEFAULT_PER_PAGE)
    assert parse_page_params({"page": "", "per_page": ""}) == PageParams(page=1, per_page=20)


def test_valid_parameters_are_read() -> None:
    assert parse_page_params({"page": "3", "per_page": str(MAX_PER_PAGE)}) == PageParams(page=3, per_page=100)


@pytest.mark.parametrize(
    ("args", "field"),
    [
        ({"page": "0"}, "page"),
        ({"page": "-1"}, "page"),
        ({"page": "two"}, "page"),
        ({"page": "1.5"}, "page"),
        ({"page": "²"}, "page"),
        ({"page": "99999999999999999999"}, "page"),
        ({"page": str(MAX_PAGE + 1)}, "page"),
        ({"page": "9" * 5000}, "page"),  # over Python's 4300-digit int() limit
        ({"per_page": "9" * 5000}, "per_page"),
        ({"page": "0" * 5000}, "page"),  # all zeros: still not a positive number
        ({"per_page": "0"}, "per_page"),
        ({"per_page": "101"}, "per_page"),
    ],
)
def test_invalid_parameters_give_validation_error(args: dict[str, str], field: str) -> None:
    with pytest.raises(ValidationFailed) as error:
        parse_page_params(args)

    assert error.value.details is not None
    assert set(error.value.details) == {field}


def test_sort_ascending_descending_and_default() -> None:
    allowed = {"name", "created_at"}

    assert parse_sort({"sort": "name"}, allowed, "-created_at") == SortSpec("name", descending=False)
    assert parse_sort({"sort": "-name"}, allowed, "-created_at") == SortSpec("name", descending=True)
    assert parse_sort({}, allowed, "-created_at") == SortSpec("created_at", descending=True)


def test_unknown_sort_field_is_rejected() -> None:
    with pytest.raises(ValidationFailed) as error:
        parse_sort({"sort": "password"}, {"name"}, "name")

    assert error.value.details == {"sort": ["Must be one of: name (prefix '-' for descending)."]}


def test_success_envelopes(app: Flask) -> None:
    with app.test_request_context():
        response, status = success({"id": 1})
        assert (status, response.get_json()) == (200, {"data": {"id": 1}})

        response, status = created({"id": 2})
        assert (status, response.get_json()) == (201, {"data": {"id": 2}})

        response, status = accepted({"job_id": "abc"})
        assert (status, response.get_json()) == (202, {"data": {"job_id": "abc"}})

        meta = {"page": 1, "per_page": 20, "total": 0, "pages": 0}
        response, status = success_list([], meta)  # type: ignore[arg-type]
        assert (status, response.get_json()) == (200, {"data": [], "meta": meta})

    assert no_content() == ("", 204)


_items = Table("pagination_test_items", MetaData(), Column("id", Integer, primary_key=True))


@pytest.fixture
def items_table(integration_app: Flask) -> Iterator[None]:
    engine = db.engine
    _items.drop(engine, checkfirst=True)
    _items.create(engine)
    with engine.begin() as connection:
        connection.execute(_items.insert(), [{"id": number} for number in range(1, 46)])
    yield
    db.session.remove()
    _items.drop(engine)


@pytest.mark.integration
@pytest.mark.usefixtures("items_table")
def test_paginate_returns_one_page_and_meta() -> None:
    items, meta = paginate(select(_items.c.id).order_by(_items.c.id), PageParams(page=2, per_page=20))

    assert items == list(range(21, 41))
    assert meta == {"page": 2, "per_page": 20, "total": 45, "pages": 3}


@pytest.mark.integration
@pytest.mark.usefixtures("items_table")
def test_page_past_the_end_is_empty_not_an_error() -> None:
    items, meta = paginate(select(_items.c.id).order_by(_items.c.id), PageParams(page=9, per_page=20))

    assert items == []
    assert meta == {"page": 9, "per_page": 20, "total": 45, "pages": 3}
