"""Readable description of a model table, compared by the unit tests with docs/contracts/db-schema.md."""

from typing import Final

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    PrimaryKeyConstraint,
    Table,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.schema import CreateColumn, CreateIndex

# Only the dialect is used; this engine never connects.
DIALECT: Final = create_engine("postgresql+psycopg://").dialect


def columns(table: Table) -> dict[str, str]:
    """Column name to its PostgreSQL DDL (type, default, identity, nullability)."""
    return {
        column.name: str(CreateColumn(column).compile(dialect=DIALECT)).removeprefix(f"{column.name} ").strip()
        for column in table.columns
    }


def primary_key(table: Table) -> tuple[str | None, list[str]]:
    constraint = next(c for c in table.constraints if isinstance(c, PrimaryKeyConstraint))
    return str(constraint.name), [column.name for column in constraint.columns]


def foreign_keys(table: Table) -> dict[str, tuple[str, str | None]]:
    """Column name to (target, ondelete). Reads the target as text, because the parent models may not exist."""
    return {
        constraint.column_keys[0]: (constraint.elements[0].target_fullname, constraint.ondelete)
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }


def checks(table: Table) -> dict[str, str]:
    return {str(c.name): str(c.sqltext) for c in table.constraints if isinstance(c, CheckConstraint)}


def uniques(table: Table) -> dict[str, list[str]]:
    return {
        str(c.name): [column.name for column in c.columns] for c in table.constraints if isinstance(c, UniqueConstraint)
    }


def indexes(table: Table) -> dict[str, str]:
    """Index name to the column list of its ``CREATE INDEX`` statement."""
    return {
        str(index.name): str(CreateIndex(index).compile(dialect=DIALECT)).partition(f" ON {table.name} ")[2]
        for index in table.indexes
    }
