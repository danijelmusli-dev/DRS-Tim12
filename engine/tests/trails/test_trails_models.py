"""C2 models are registered in the metadata and match docs/contracts/db-schema.md."""

import pytest
from sqlalchemy import CheckConstraint, Table

import app.social.models
import app.trails.models  # noqa: F401  (importing registers the tables)
from app.extensions import db

C2_COLUMNS: dict[str, list[str]] = {
    "massifs": ["id", "name"],
    "tags": ["id", "code"],
    "trails": [
        "id",
        "author_id",
        "massif_id",
        "name",
        "trail_type",
        "length_km",
        "ascent_m",
        "peak_elevation_m",
        "peak_lat",
        "peak_lon",
        "season",
        "start_time_of_day",
        "duration_min",
        "difficulty",
        "group_size",
        "equipment",
        "image_url",
        "created_at",
        "updated_at",
    ],
    "trail_sections": ["id", "trail_id", "position", "description"],
    "trail_tags": ["trail_id", "tag_id"],
    "ratings": ["user_id", "trail_id", "value", "created_at", "updated_at"],
    "comments": ["id", "user_id", "trail_id", "title", "text", "image_url", "created_at"],
    "favorites": ["user_id", "trail_id", "created_at"],
}


def _table(name: str) -> Table:
    return db.metadata.tables[name]


@pytest.mark.parametrize(("name", "columns"), list(C2_COLUMNS.items()))
def test_table_has_the_contract_columns(name: str, columns: list[str]) -> None:
    assert sorted(column.name for column in _table(name).columns) == sorted(columns)


@pytest.mark.parametrize("name", list(C2_COLUMNS))
def test_only_image_url_is_nullable(name: str) -> None:
    assert {column.name for column in _table(name).columns if column.nullable} <= {"image_url"}


@pytest.mark.parametrize(
    ("name", "column", "ondelete"),
    [
        ("trails", "author_id", "CASCADE"),
        ("trails", "massif_id", "RESTRICT"),
        ("trail_sections", "trail_id", "CASCADE"),
        ("trail_tags", "trail_id", "CASCADE"),
        ("ratings", "user_id", "CASCADE"),
        ("ratings", "trail_id", "CASCADE"),
        ("comments", "user_id", "CASCADE"),
        ("comments", "trail_id", "CASCADE"),
        ("favorites", "user_id", "CASCADE"),
        ("favorites", "trail_id", "CASCADE"),
    ],
)
def test_foreign_keys_follow_the_delete_policy(name: str, column: str, ondelete: str) -> None:
    (foreign_key,) = _table(name).columns[column].foreign_keys
    assert foreign_key.ondelete == ondelete


def test_enumerations_and_ranges_have_named_check_constraints() -> None:
    names = {str(item.name) for item in _table("trails").constraints if isinstance(item, CheckConstraint)}
    assert names == {
        f"ck_trails_{column}"
        for column in (
            "trail_type",
            "season",
            "start_time_of_day",
            "difficulty",
            "length_km",
            "ascent_m",
            "peak_elevation_m",
            "peak_lat",
            "peak_lon",
            "duration_min",
            "group_size",
        )
    }
