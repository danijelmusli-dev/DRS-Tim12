"""ORM model of the uploads module: ``images`` (docs/contracts/db-schema.md, C1; decision O3)."""

from datetime import datetime
from typing import Final

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Identity, Index, LargeBinary, String, func
from sqlalchemy.orm import Mapped, deferred, mapped_column

from app.extensions import Base

CONTENT_TYPES: Final = ("image/jpeg", "image/png", "image/webp")
MAX_IMAGE_BYTES: Final = 5 * 1024 * 1024  # REQ-21


class Image(Base):
    __tablename__ = "images"
    __table_args__ = (
        CheckConstraint(f"content_type IN ({', '.join(repr(value) for value in CONTENT_TYPES)})", name="content_type"),
        CheckConstraint(f"size_bytes BETWEEN 1 AND {MAX_IMAGE_BYTES}", name="size_bytes"),
        Index("ix_images_owner_id", "owner_id"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    content_type: Mapped[str] = mapped_column(String(16))
    size_bytes: Mapped[int]
    data: Mapped[bytes] = deferred(
        mapped_column(LargeBinary, nullable=False)
    )  # loaded only when the image itself is served
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
