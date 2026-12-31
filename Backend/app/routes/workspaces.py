"""Workspace management endpoints.

GET /workspaces uses AuthenticatedUser (no workspace required).
POST /workspaces uses AuthenticatedUser (creates a new workspace).
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.auth import AuthenticatedUser, get_authenticated_user
from app.config import settings
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.schemas.common import StorableText

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


class WorkspaceOut(BaseModel):
    id: uuid.UUID
    name: str
    role: str
    createdAt: str


class WorkspaceCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    # workspaces.name is VARCHAR(255); reject blank/oversized names with a 422
    # instead of letting the database raise.
    name: StorableText = Field(min_length=1, max_length=255)


@router.get("")
def list_workspaces(auth: AuthenticatedUser = Depends(get_authenticated_user)):
    """List all workspaces the current user belongs to.

    Uses lightweight auth — no workspace resolution required.
    This allows multi-workspace users to list their workspaces
    before selecting one.
    """
    rows = auth.db.execute(
        select(Workspace.id, Workspace.name, Workspace.created_at, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == auth.user.id)
        .order_by(Workspace.created_at.asc(), Workspace.id.asc())
    ).all()

    return {
        "data": [
            WorkspaceOut(
                id=row.id,
                name=row.name,
                role=row.role,
                createdAt=row.created_at.isoformat(),
            )
            for row in rows
        ]
    }


@router.post("", status_code=201)
def create_workspace(
    body: WorkspaceCreate,
    auth: AuthenticatedUser = Depends(get_authenticated_user),
):
    """Create a new workspace and make the current user the owner.

    A user may create at most `max_workspaces_per_user` workspaces; without a
    cap one account could fill the database. The user row is locked first so
    parallel requests cannot all pass the count.
    """
    db = auth.db
    db.execute(select(User.id).where(User.id == auth.user.id).with_for_update())
    created = db.scalar(
        select(func.count()).select_from(Workspace).where(Workspace.created_by == auth.user.id)
    )
    if created >= settings.max_workspaces_per_user:
        raise HTTPException(
            status_code=409,
            detail=f"You can create at most {settings.max_workspaces_per_user} workspaces.",
        )
    workspace = Workspace(name=body.name, created_by=auth.user.id)
    db.add(workspace)
    db.flush()

    member = WorkspaceMember(
        user_id=auth.user.id,
        workspace_id=workspace.id,
        role="owner",
    )
    db.add(member)
    db.commit()

    return {
        "data": WorkspaceOut(
            id=workspace.id,
            name=workspace.name,
            role="owner",
            createdAt=workspace.created_at.isoformat(),
        )
    }
