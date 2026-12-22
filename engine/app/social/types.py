"""Data returned by the social services to other modules (docs/contracts/module-interfaces.md, C2)."""

from dataclasses import dataclass

from app.trails.types import Difficulty


@dataclass(frozen=True, slots=True)
class TopAuthor:
    author_id: int
    first_name: str
    last_name: str
    avg_rating: float  # average of all ratings over all of the author's trails, 2 decimals
    rating_count: int  # always >= 1


@dataclass(frozen=True, slots=True)
class TrailSocial:
    """Ratings and favorites of one trail, as one user sees them."""

    avg_rating: float | None  # None when the trail has no ratings
    rating_count: int
    favorites_count: int
    my_rating: int | None
    is_favorite: bool


@dataclass(frozen=True, slots=True)
class TrailCounts:
    """Ratings and favorites of one trail, the same for every viewer (list pages)."""

    avg_rating: float | None  # None when the trail has no ratings
    rating_count: int
    favorites_count: int


@dataclass(frozen=True, slots=True)
class TrailSummary:
    id: int
    name: str
    difficulty: Difficulty
    avg_rating: float | None  # None when the trail has no ratings


@dataclass(frozen=True, slots=True)
class AuthorStats:
    trail_count: int
    avg_rating: float | None  # None when the author has no ratings (decision O2)
    rating_count: int
    trails: list[TrailSummary]
