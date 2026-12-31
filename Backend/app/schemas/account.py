import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.account_note import NOTE_MAX_LENGTH, AccountNote
from app.schemas.common import StorableText

# The pipeline stages a user can put an account in. Keep in step with `Status`
# in Frontend/src/types/dashboard.ts.
AccountStatus = Literal["New", "Reviewing", "Ready for Outreach", "Dismissed"]


class AccountStatusUpdate(BaseModel):
    """Body of PATCH /accounts/{id}. Status is the only user-editable field."""

    # Refuse unknown fields instead of ignoring them, so a client can never
    # believe it changed something this endpoint does not write.
    model_config = ConfigDict(extra="forbid")

    status: AccountStatus


class AccountStatusOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str


class AccountNoteCreate(BaseModel):
    """Body of POST /accounts/{id}/notes."""

    # Unknown fields are refused (a client cannot set the author or time), and
    # surrounding whitespace is trimmed before the length checks run.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    body: StorableText = Field(min_length=1, max_length=NOTE_MAX_LENGTH)


class NoteAuthor(BaseModel):
    id: uuid.UUID
    name: str


class AccountNoteOut(BaseModel):
    id: uuid.UUID
    accountId: uuid.UUID
    body: str
    # None when the author's user record has since been removed.
    author: NoteAuthor | None
    createdAt: datetime

    @classmethod
    def from_model(cls, note: AccountNote) -> "AccountNoteOut":
        author = note.author
        return cls(
            id=note.id,
            accountId=note.account_id,
            body=note.body,
            author=(
                NoteAuthor(id=author.id, name=author.display_name or author.email)
                if author is not None
                else None
            ),
            createdAt=note.created_at,
        )


class AccountListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    domain: str | None
    industry: str | None
    employee_count: int | None
    location: str | None
    created_at: datetime


class AccountDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    domain: str | None
    industry: str | None
    employee_count: int | None
    location: str | None
    description: str | None
    created_at: datetime
    updated_at: datetime
