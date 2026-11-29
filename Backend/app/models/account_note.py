"""Free-text notes a user writes about an account (the drawer's "Notes" box).

Append-only from the product's point of view: the UI can add and list notes
but not edit or delete them, so there are no routes for that either.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# Longest note accepted, in characters. The API schema and the CHECK
# constraint below both use it.
NOTE_MAX_LENGTH = 5000


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AccountNote(Base):
    __tablename__ = "account_notes"
    __table_args__ = (
        CheckConstraint(
            f"char_length(btrim(body)) > 0 AND char_length(body) <= {NOTE_MAX_LENGTH}",
            name="ck_account_notes_body_length",
        ),
        # Serves "notes for this account, oldest first" and the cascade from accounts.
        Index("ix_account_notes_account_id_created_at", "account_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Kept when the author's user row is removed; the note then has no author.
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    # Read when serializing a note; list queries load it with selectinload.
    author: Mapped["User | None"] = relationship("User")


from app.models.user import User  # noqa: E402, F401
