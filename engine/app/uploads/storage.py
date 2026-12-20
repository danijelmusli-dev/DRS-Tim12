"""Where image bytes are kept: the ``ImageStorage`` interface and its PostgreSQL implementation (decision O3).

``upload_image`` and the image route depend on the interface only, so another store (for example Cloudinary, REQ-65)
can be added without changing them. The database implementation writes in its own short session, so saving an image
never commits or rolls back the caller's unfinished changes.
"""

from dataclasses import dataclass
from typing import Final, Protocol

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.extensions import db
from app.uploads.models import Image

MAX_IMAGE_ID: Final = 2**31 - 1  # ``images.id`` is a 32-bit INTEGER; a larger number cannot exist


@dataclass(frozen=True, slots=True)
class StoredImage:
    content_type: str
    data: bytes


class ImageStorage(Protocol):
    def save(self, owner_id: int, content_type: str, data: bytes) -> int:
        """Store one image and return its id."""
        ...

    def load(self, image_id: int) -> StoredImage | None:
        """The image, or ``None`` when there is none with this id."""
        ...

    def delete(self, image_id: int) -> None:
        """Remove the image; nothing happens when there is none."""
        ...


class DatabaseImageStorage:
    """``images`` table in PostgreSQL. The owner must already be committed (the foreign key is checked at once)."""

    def save(self, owner_id: int, content_type: str, data: bytes) -> int:
        with Session(db.engine) as session, session.begin():
            image = Image(owner_id=owner_id, content_type=content_type, size_bytes=len(data), data=data)
            session.add(image)
            session.flush()
            return image.id

    def load(self, image_id: int) -> StoredImage | None:
        if not 0 < image_id <= MAX_IMAGE_ID:
            return None
        row = db.session.execute(select(Image.content_type, Image.data).where(Image.id == image_id)).one_or_none()
        return None if row is None else StoredImage(content_type=row.content_type, data=row.data)

    def delete(self, image_id: int) -> None:
        if not 0 < image_id <= MAX_IMAGE_ID:
            return
        with Session(db.engine) as session, session.begin():
            session.execute(delete(Image).where(Image.id == image_id))
