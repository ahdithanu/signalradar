"""Adversarial regression tests — an attacker with the source, a free account,
and time.

These pin defences that must never regress:
  - every private route refuses an unauthenticated caller (logged-out access);
  - the X-Workspace-Id header can't reach a workspace you don't belong to;
  - request bodies can't set server-owned fields (id, owner, author, role);
  - the account/signal search and sort params can't be used for SQL injection
    or to read another tenant's rows.

They complement the existing tenant-isolation (test_tenant_isolation.py),
JWT (test_auth_jwt.py), roles and limits (test_phase05_security.py) suites.
"""

import uuid

import pytest
from sqlalchemy import func, select

from app import auth
from app.auth import (
    HTTPException,
    WorkspaceContext,
    _resolve_workspace_context,
    get_authenticated_user,
    get_workspace_context,
)
from app.config import settings
from app.main import app
from app.models.account import Account


# Every route that must never answer an unauthenticated caller. One entry per
# (method, path); bodies are valid so only the auth check can fire.
_ID = "11111111-1111-1111-1111-111111111111"
PRIVATE_ROUTES = [
    ("get", "/accounts/dashboard", None),
    ("get", "/accounts", None),
    ("get", f"/accounts/{_ID}", None),
    ("patch", f"/accounts/{_ID}", {"status": "New"}),
    ("get", f"/accounts/{_ID}/notes", None),
    ("post", f"/accounts/{_ID}/notes", {"body": "hello"}),
    ("get", "/signals", None),
    ("get", f"/signals/{_ID}", None),
    ("get", f"/signals/{_ID}/evidence", None),
    ("get", "/workspaces", None),
    ("post", "/workspaces", {"name": "Attacker WS"}),
    ("get", "/admin/ingestion-runs", None),
]


# ── Logged-out access ────────────────────────────────────────────────────────

class TestLoggedOutAccessIsBlocked:
    """With auth enabled and no token, nothing private is reachable."""

    @pytest.fixture()
    def auth_on(self, client, monkeypatch):
        # conftest disables auth for the suite; turn it back on for these tests
        # and make sure no other test's dependency override is in effect.
        app.dependency_overrides.pop(get_workspace_context, None)
        app.dependency_overrides.pop(get_authenticated_user, None)
        monkeypatch.setattr(settings, "auth_enabled", True)
        monkeypatch.setattr(settings, "supabase_url", "https://unit-test.supabase.co")
        return client

    @pytest.mark.parametrize("method, path, body", PRIVATE_ROUTES)
    def test_no_token_is_401(self, auth_on, method, path, body):
        resp = getattr(auth_on, method)(path, json=body) if body else getattr(auth_on, method)(path)
        assert resp.status_code == 401, f"{method.upper()} {path} answered {resp.status_code}"

    @pytest.mark.parametrize("method, path, body", PRIVATE_ROUTES)
    def test_garbage_bearer_is_401(self, auth_on, method, path, body):
        headers = {"Authorization": "Bearer not-a-real-jwt"}
        resp = (
            getattr(auth_on, method)(path, json=body, headers=headers)
            if body
            else getattr(auth_on, method)(path, headers=headers)
        )
        assert resp.status_code == 401, f"{method.upper()} {path} answered {resp.status_code}"

    def test_health_stays_public(self, auth_on):
        # The platform health check is intentionally unauthenticated.
        assert auth_on.get("/health").status_code == 200


# ── X-Workspace-Id can't cross tenants ───────────────────────────────────────

class TestWorkspaceHeaderMembershipEnforced:
    """A member of one workspace can't pass another workspace's id and get in."""

    def test_header_for_a_workspace_you_are_not_in_is_403(
        self, db_session, workspace_a, workspace_b, monkeypatch
    ):
        # With auth ON: user A is a member of workspace A only. Aiming the
        # X-Workspace-Id header at workspace B must be refused with 403, not
        # silently honoured.
        monkeypatch.setattr(settings, "auth_enabled", True)
        monkeypatch.setattr(auth, "_authenticate", lambda db, authz: workspace_a["user"])

        with pytest.raises(HTTPException) as exc:
            _resolve_workspace_context(
                db_session,
                authorization="Bearer stub",
                x_workspace_id=str(workspace_b["workspace"].id),
            )
        assert exc.value.status_code == 403

    def test_dev_context_ignores_a_nonmember_workspace_header(
        self, db_session, workspace_b
    ):
        # With auth disabled, an unknown/nonmember X-Workspace-Id must fall back
        # to the dev workspace, never silently adopt workspace B.
        ctx = _resolve_workspace_context(
            db_session,
            authorization=None,
            x_workspace_id=str(workspace_b["workspace"].id),
        )
        assert ctx.workspace_id != workspace_b["workspace"].id

    def test_malformed_workspace_header_does_not_crash(self, db_session):
        ctx = _resolve_workspace_context(
            db_session, authorization=None, x_workspace_id="not-a-uuid"
        )
        # Falls back to the dev workspace rather than 500-ing on a bad UUID.
        assert ctx.workspace_id is not None


# ── Mass assignment ──────────────────────────────────────────────────────────

def _as_workspace_a(db_session, workspace_a, role="owner"):
    app.dependency_overrides[get_workspace_context] = lambda: WorkspaceContext(
        user=workspace_a["user"],
        workspace_id=workspace_a["workspace"].id,
        role=role,
        db=db_session,
    )


class TestMassAssignment:
    def test_patch_status_rejects_server_owned_fields(
        self, client, db_session, workspace_a, account_in_a
    ):
        _as_workspace_a(db_session, workspace_a)
        before = account_in_a.workspace_id
        # Try to move the account to another workspace while changing status.
        resp = client.patch(
            f"/accounts/{account_in_a.id}",
            json={"status": "Reviewing", "workspace_id": str(uuid.uuid4())},
        )
        assert resp.status_code == 422  # extra="forbid"
        db_session.expire_all()
        assert db_session.get(Account, account_in_a.id).workspace_id == before

    def test_note_author_is_the_caller_not_the_body(
        self, client, db_session, workspace_a, account_in_a
    ):
        _as_workspace_a(db_session, workspace_a)
        # Try to attribute the note to someone else.
        resp = client.post(
            f"/accounts/{account_in_a.id}/notes",
            json={"body": "spoofed", "author_id": str(uuid.uuid4())},
        )
        assert resp.status_code == 422  # extra="forbid" rejects author_id
        from app.models.account_note import AccountNote

        count = db_session.scalar(
            select(func.count()).select_from(AccountNote).where(
                AccountNote.account_id == account_in_a.id
            )
        )
        assert count == 0  # nothing written

    def test_create_workspace_ignores_client_supplied_id_and_owner(
        self, client, db_session, workspace_a
    ):
        # Lightweight auth (no workspace resolution) for /workspaces.
        app.dependency_overrides[get_authenticated_user] = lambda: auth.AuthenticatedUser(
            user=workspace_a["user"], db=db_session
        )
        forged_id = str(uuid.uuid4())
        resp = client.post(
            "/workspaces",
            json={
                "name": "My WS",
                "id": forged_id,
                "created_by": str(uuid.uuid4()),
                "role": "superadmin",
            },
        )
        assert resp.status_code == 201
        data = resp.json()["data"]
        # Server generated its own id; the forged one was not used.
        assert data["id"] != forged_id
        # The creator is always "owner" — not whatever role the body asked for.
        assert data["role"] == "owner"


# ── Injection via search / sort params ───────────────────────────────────────

class TestSearchAndSortInjection:
    def test_sql_metacharacters_in_search_do_not_execute_or_leak(
        self, client, db_session, workspace_a, workspace_b, account_in_a, account_in_b
    ):
        _as_workspace_a(db_session, workspace_a)
        for payload in [
            "' OR '1'='1",
            "'; DROP TABLE accounts; --",
            "%",            # LIKE wildcard — must not match across tenants
            "_",
            "acme-a.com' UNION SELECT * FROM users --",
        ]:
            resp = client.get("/accounts", params={"search": payload})
            assert resp.status_code == 200, f"search {payload!r} errored"
            names = [a["name"] for a in resp.json()["data"]]
            # Only workspace A's rows ever come back, wildcard or not.
            assert "Beta Inc (B)" not in names
        # The table is still there afterwards.
        assert db_session.scalar(select(func.count()).select_from(Account)) >= 2

    def test_bad_sort_and_order_are_rejected(self, client, db_session, workspace_a):
        _as_workspace_a(db_session, workspace_a)
        assert client.get("/accounts", params={"sort_by": "password"}).status_code == 422
        assert client.get("/accounts", params={"order": "; DROP"}).status_code == 422
        assert client.get("/accounts", params={"limit": 100000}).status_code == 422
        assert client.get("/accounts", params={"offset": -1}).status_code == 422


# ── Response hardening ───────────────────────────────────────────────────────

class TestResponseHardening:
    def test_every_response_sets_nosniff(self, client, db_session, workspace_a):
        _as_workspace_a(db_session, workspace_a)
        resp = client.get("/accounts/dashboard")
        assert resp.headers.get("x-content-type-options") == "nosniff"

    def test_health_sets_nosniff(self, client):
        assert client.get("/health").headers.get("x-content-type-options") == "nosniff"


class TestInteractiveDocsOffInProduction:
    """The Swagger UI and OpenAPI schema enumerate every route — not in prod."""

    def test_docs_and_schema_served_outside_production(self, client):
        # The suite runs with APP_ENV=test (not production), so docs are on.
        assert client.get("/openapi.json").status_code == 200

    def test_docs_and_schema_absent_in_production(self):
        # Import app.main in a clean subprocess with a production environment so
        # the reload can't disturb this process's already-imported modules.
        import os
        import subprocess
        import sys

        env = {
            **os.environ,
            "APP_ENV": "production",
            "AUTH_ENABLED": "true",
            "SUPABASE_URL": "https://real.supabase.co",
            # create_engine is lazy, so a dummy URL is fine for an import.
            "DATABASE_URL": "postgresql://u:p@127.0.0.1:1/none",
        }
        result = subprocess.run(
            [sys.executable, "-c", "import app.main as m; print(m.app.docs_url, m.app.openapi_url)"],
            capture_output=True, text=True, env=env, cwd=os.getcwd(),
        )
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == "None None", result.stdout
