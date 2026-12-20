"""C2 service stubs and shared types (module-interfaces.md, C2)."""

import dataclasses
import inspect
import logging

import pytest

from app.social import services
from app.social.services import get_author_stats, get_top_authors, invalidate_trail_caches
from app.social.types import AuthorStats, TopAuthor, TrailSummary
from app.trails.types import Difficulty


def test_signatures_match_the_contract() -> None:
    top = inspect.signature(get_top_authors)
    stats = inspect.signature(get_author_stats)
    invalidate = inspect.signature(invalidate_trail_caches)
    assert list(top.parameters) == ["limit"]
    assert top.return_annotation == list[TopAuthor]
    assert list(stats.parameters) == ["author_id"]
    assert stats.return_annotation == AuthorStats | None
    assert not invalidate.parameters
    assert invalidate.return_annotation is None


@pytest.mark.parametrize("limit", [1, 5, 50])
def test_get_top_authors_stub_returns_empty_list(limit: int) -> None:
    assert get_top_authors(limit) == []


@pytest.mark.parametrize("limit", [-1, 0, 51])
def test_get_top_authors_rejects_limit_out_of_range(limit: int) -> None:
    with pytest.raises(ValueError, match="limit"):
        get_top_authors(limit)


def test_get_author_stats_stub_returns_none() -> None:
    assert get_author_stats(1) is None


def test_invalidate_trail_caches_stub_logs_and_returns(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger=services.__name__):
        invalidate_trail_caches()
    assert "social stub: invalidate trail caches" in caplog.text


@pytest.mark.parametrize(
    ("data_class", "fields"),
    [
        (TopAuthor, ["author_id", "first_name", "last_name", "avg_rating", "rating_count"]),
        (TrailSummary, ["id", "name", "difficulty", "avg_rating"]),
        (AuthorStats, ["trail_count", "avg_rating", "rating_count", "trails"]),
    ],
)
def test_shared_type_fields(data_class: type, fields: list[str]) -> None:
    assert [field.name for field in dataclasses.fields(data_class)] == fields


def test_shared_types_are_immutable() -> None:
    author = TopAuthor(author_id=3, first_name="Jovan", last_name="Petrović", avg_rating=4.38, rating_count=21)
    with pytest.raises(dataclasses.FrozenInstanceError):
        author.avg_rating = 5.0  # type: ignore[misc]


def test_difficulty_values() -> None:
    assert [item.value for item in Difficulty] == ["easy", "medium", "hard"]
