"""ORM models of the users module: ``users`` and ``role_requests`` (docs/contracts/db-schema.md, C1)."""

from datetime import date, datetime
from typing import Final

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Identity, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.types import HIKER_ROLE, ROLES
from app.extensions import Base

GENDERS: Final = ("male", "female", "other")
DEFAULT_ROLE: Final = HIKER_ROLE
PENDING: Final = "pending"
APPROVED: Final = "approved"
REJECTED: Final = "rejected"
REQUEST_STATUSES: Final = (PENDING, APPROVED, REJECTED)
ALL_STATUSES: Final = "all"  # list filter only, never stored
MAX_ID: Final = 2**31 - 1  # ids are 32-bit INTEGER identity columns; a larger number cannot exist


def _in_list(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint(_in_list("gender", GENDERS), name="gender"),
        CheckConstraint(_in_list("role", ROLES), name="role"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    first_name: Mapped[str] = mapped_column(String(50))
    last_name: Mapped[str] = mapped_column(String(50))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    birth_date: Mapped[date]
    gender: Mapped[str] = mapped_column(String(16))
    country: Mapped[str] = mapped_column(String(100))
    street: Mapped[str] = mapped_column(String(150))
    street_number: Mapped[str] = mapped_column(String(20))
    role: Mapped[str] = mapped_column(String(16), server_default=DEFAULT_ROLE)
    avatar_url: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class RoleRequest(Base):
    __tablename__ = "role_requests"
    __table_args__ = (
        CheckConstraint(_in_list("status", REQUEST_STATUSES), name="status"),
        CheckConstraint(
            "(status = 'pending' AND reviewed_at IS NULL AND rejection_reason IS NULL)"
            " OR (status = 'approved' AND reviewed_at IS NOT NULL AND rejection_reason IS NULL)"
            " OR (status = 'rejected' AND reviewed_at IS NOT NULL AND rejection_reason IS NOT NULL)",
            name="decision",
        ),
        Index("uq_role_requests_user_pending", "user_id", unique=True, postgresql_where=text("status = 'pending'")),
        Index("ix_role_requests_status_created_at", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(16), server_default=PENDING)
    rejection_reason: Mapped[str | None] = mapped_column(String(500))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # ORM only (no column): the requester, for the admin list. ``lazy="raise"`` forces an explicit ``joinedload``, so a
    # list can never fall into one query per row.
    user: Mapped[User] = relationship(foreign_keys=[user_id], lazy="raise")


Index("ix_users_role_created_at", User.role, User.created_at.desc())
