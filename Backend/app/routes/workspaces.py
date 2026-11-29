"""Workspace management endpoints.

GET /workspaces uses AuthenticatedUser (no workspace required).
POST /workspaces uses AuthenticatedUser (creates a new workspace).
"""

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.auth import AuthenticatedUser, get_authenticated_user
from app.models.workspace import Workspace, WorkspaceMember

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
    name: str = Field(min_length=1, max_length=255)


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
    """Create a new workspace and make the current user the owner."""
    db = auth.db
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
