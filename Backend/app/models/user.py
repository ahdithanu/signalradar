"""User model.

The id comes from Supabase Auth (auth.users.id) — it is NOT auto-generated.
Users are upserted on first authenticated request, never created via a
registration endpoint in our backend.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import String, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True
    )
    # Not unique: identity is `id` (the Supabase user id). Supabase can give a
    # new id to an address already stored here (account deleted and created
    # again), and a unique email locked that person out with a 500.
    email: Mapped[str] = mapped_column(
        String(320), nullable=False, index=True
    )
    display_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    workspace_memberships: Mapped[list["WorkspaceMember"]] = relationship(
        "WorkspaceMember", back_populates="user"
    )


from app.models.workspace import WorkspaceMember  # noqa: E402, F401
