"""Shape of the C1 tables against docs/contracts/db-schema.md (no database needed)."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Table

from app.extensions import db
from app.uploads.models import Image
from app.users.models import RoleRequest, User


def _table(model: type) -> Table:
    return model.__table__  # type: ignore[attr-defined, no-any-return]


def _check_names(table: Table) -> set[str]:
    return {c.name for c in table.constraints if isinstance(c, CheckConstraint)}  # type: ignore[misc]


def _fk_rules(table: Table) -> dict[str, str | None]:
    return {next(iter(c.column_keys)): c.ondelete for c in table.constraints if isinstance(c, ForeignKeyConstraint)}


def test_tables_are_registered() -> None:
    assert {"users", "role_requests", "images"} <= set(db.metadata.tables)


def test_users_constraints() -> None:
    table = _table(User)
    assert _check_names(table) == {"ck_users_email_lowercase", "ck_users_gender", "ck_users_role"}
    assert table.c.email.unique
    assert table.c.avatar_url.nullable
    assert not table.c.password_hash.nullable


def test_role_requests_constraints() -> None:
    table = _table(RoleRequest)
    assert _check_names(table) == {"ck_role_requests_status", "ck_role_requests_decision"}
    assert _fk_rules(table) == {"user_id": "CASCADE", "reviewed_by": "SET NULL"}
    pending = next(i for i in table.indexes if i.name == "uq_role_requests_user_pending")
    assert pending.unique
    assert "pending" in str(pending.dialect_options["postgresql"]["where"])


def test_images_constraints() -> None:
    table = _table(Image)
    assert _check_names(table) == {"ck_images_content_type", "ck_images_size_bytes"}
    assert _fk_rules(table) == {"owner_id": "CASCADE"}
    assert not table.c.data.nullable


def test_users_ddl_for_postgresql() -> None:
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import CreateTable

    ddl = str(CreateTable(_table(User)).compile(dialect=postgresql.dialect()))  # type: ignore[no-untyped-call]
    assert "id INTEGER GENERATED ALWAYS AS IDENTITY" in ddl
    assert "password_hash VARCHAR(255) NOT NULL" in ddl
    assert "role VARCHAR(16) DEFAULT 'hiker' NOT NULL" in ddl
    assert "created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL" in ddl
    assert "CHECK (role IN ('hiker', 'author', 'admin'))" in ddl


def test_users_role_index_is_descending_on_created_at() -> None:
    index = next(i for i in _table(User).indexes if i.name == "ix_users_role_created_at")
    assert [str(e) for e in index.expressions] == ["users.role", "users.created_at DESC"]
