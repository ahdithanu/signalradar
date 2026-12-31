"""Security audit (2026-12-31): each test replays an attack that worked
against a local copy of the API, and pins the fix.

- Odd input (NUL bytes, unpaired surrogates, offsets past Postgres' bigint)
  is a 422, not a 500.
- One user cannot create unlimited workspaces, and one account cannot hold
  unlimited notes, so a single sign-up cannot fill the database.
- A brand-new user's parallel first requests do not fail on the user insert.
- New users' email addresses stay out of the logs.
- The interactive API docs are not served in production.
"""

import logging
import threading
import uuid

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import auth
from app.auth import (
    AuthenticatedUser,
    WorkspaceContext,
    get_authenticated_user,
    get_workspace_context,
)
from app.config import Settings, settings
from app.db import SessionLocal
from app.main import app
from app.models.account import Account
from app.models.account_note import AccountNote
from app.models.user import User
from app.models.workspace import Workspace

# Largest value a Postgres BIGINT holds; OFFSET and LIMIT are BIGINT.
BIGINT_MAX = 2**63 - 1
JSON = {"Content-Type": "application/json"}


@pytest.fixture()
def as_a(client, db_session, workspace_a):
    """The test client, signed in as workspace A's owner on every route."""
    user = workspace_a["user"]
    app.dependency_overrides[get_workspace_context] = lambda: WorkspaceContext(
        user=user,
        workspace_id=workspace_a["workspace"].id,
        role="owner",
        db=db_session,
    )
    app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(
        user=user, db=db_session
    )
    return client  # the `client` fixture clears the overrides at teardown


def _note_count(db_session, account_id) -> int:
    return db_session.scalar(
        select(func.count()).select_from(AccountNote).where(AccountNote.account_id == account_id)
    )


def _workspaces_created_by(db_session, user_id) -> int:
    return db_session.scalar(
        select(func.count()).select_from(Workspace).where(Workspace.created_by == user_id)
    )


# ── Odd input ───────────────────────────────────────────────────────────────

class TestOddInputIsRejectedNotA500:
    @pytest.mark.parametrize(
        "path",
        [
            "/accounts?search=a%00b",
            "/accounts?industry=a%00b",
            "/signals?signal_type=a%00b",
            f"/accounts?offset={BIGINT_MAX + 1}",
            f"/signals?offset={BIGINT_MAX + 1}",
        ],
    )
    def test_query_parameters(self, as_a, path):
        assert as_a.get(path).status_code == 422

    def test_largest_offset_postgres_accepts_still_works(self, as_a):
        r = as_a.get(f"/accounts?offset={BIGINT_MAX}")
        assert r.status_code == 200
        assert r.json()["data"] == []

    @pytest.mark.parametrize(
        "raw",
        [b'{"body": "a\\u0000b"}', b'{"body": "unpaired \\ud800 surrogate"}'],
        ids=["nul", "surrogate"],
    )
    def test_note_body(self, as_a, db_session, account_in_a, raw):
        r = as_a.post(f"/accounts/{account_in_a.id}/notes", content=raw, headers=JSON)
        assert r.status_code == 422
        assert _note_count(db_session, account_in_a.id) == 0

    @pytest.mark.parametrize(
        "raw",
        [b'{"name": "a\\u0000b"}', b'{"name": "\\udfff team"}'],
        ids=["nul", "surrogate"],
    )
    def test_workspace_name(self, as_a, db_session, workspace_a, raw):
        r = as_a.post("/workspaces", content=raw, headers=JSON)
        assert r.status_code == 422
        assert _workspaces_created_by(db_session, workspace_a["user"].id) == 1

    def test_ordinary_unicode_is_still_accepted(self, as_a, account_in_a):
        body = "Café — 日本語 — 🚀 tabs\tand\nnewlines"
        r = as_a.post(f"/accounts/{account_in_a.id}/notes", json={"body": body})
        assert r.status_code == 201
        assert r.json()["data"]["body"] == body
        assert as_a.get("/accounts?search=Café 🚀").status_code == 200


# ── One sign-up cannot fill the database ────────────────────────────────────

class TestWorkspaceCreationIsCapped:
    def test_default_cap(self):
        assert Settings(_env_file=None).max_workspaces_per_user == 20

    def test_user_cannot_create_past_the_cap(self, as_a, db_session, workspace_a, monkeypatch):
        monkeypatch.setattr(settings, "max_workspaces_per_user", 3)
        user_id = workspace_a["user"].id
        # The fixture already made one workspace for this user.
        assert as_a.post("/workspaces", json={"name": "Two"}).status_code == 201
        assert as_a.post("/workspaces", json={"name": "Three"}).status_code == 201

        r = as_a.post("/workspaces", json={"name": "Four"})
        assert r.status_code == 409
        assert "3 workspaces" in r.json()["detail"]
        assert _workspaces_created_by(db_session, user_id) == 3

    def test_cap_counts_only_the_callers_workspaces(
        self, as_a, db_session, workspace_a, workspace_b, monkeypatch
    ):
        monkeypatch.setattr(settings, "max_workspaces_per_user", 2)
        # Workspace B belongs to someone else and does not count against A.
        assert as_a.post("/workspaces", json={"name": "Second"}).status_code == 201
        assert as_a.post("/workspaces", json={"name": "Third"}).status_code == 409


class TestNotesPerAccountAreCapped:
    def test_default_cap(self):
        assert Settings(_env_file=None).max_notes_per_account == 200

    def test_account_cannot_take_notes_past_the_cap(
        self, as_a, db_session, workspace_a, account_in_a, monkeypatch
    ):
        monkeypatch.setattr(settings, "max_notes_per_account", 2)
        url = f"/accounts/{account_in_a.id}/notes"
        assert as_a.post(url, json={"body": "one"}).status_code == 201
        assert as_a.post(url, json={"body": "two"}).status_code == 201

        r = as_a.post(url, json={"body": "three"})
        assert r.status_code == 409
        assert "2 notes" in r.json()["detail"]
        assert _note_count(db_session, account_in_a.id) == 2
        assert len(as_a.get(url).json()["data"]) == 2

        # The cap is per account: another account still takes notes.
        other = Account(workspace_id=workspace_a["workspace"].id, name="Other", status="New")
        db_session.add(other)
        db_session.flush()
        assert as_a.post(f"/accounts/{other.id}/notes", json={"body": "ok"}).status_code == 201


# ── First sign-in ───────────────────────────────────────────────────────────

class TestNewUsersFirstRequests:
    def test_parallel_first_requests_do_not_fail_on_the_user_insert(self, monkeypatch):
        """Two requests that both find no user row must both succeed.

        A barrier right after the user lookup holds each request until the
        other has also found no row, which is the window a browser's parallel
        first requests hit. Runs on real committed sessions and cleans up.
        """
        user_id = uuid.uuid4()
        email = f"race-{user_id.hex[:8]}@test.local"
        barrier = threading.Barrier(2, timeout=3)
        real_get = Session.get

        def get_then_wait_for_the_other(self, entity, ident, *args, **kwargs):
            found = real_get(self, entity, ident, *args, **kwargs)
            if entity is User and ident == user_id and found is None:
                if not self.info.get("looked_up"):
                    self.info["looked_up"] = True
                    try:
                        barrier.wait()
                    except threading.BrokenBarrierError:
                        pass
            return found

        monkeypatch.setattr(Session, "get", get_then_wait_for_the_other)
        errors: list[Exception] = []

        def first_request():
            db = SessionLocal()
            try:
                auth._upsert_user(db, user_id, email)
                db.commit()
            except Exception as exc:  # the assertion below reports it
                errors.append(exc)
            finally:
                db.close()

        threads = [threading.Thread(target=first_request) for _ in range(2)]
        try:
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=15)
            assert errors == []
        finally:
            cleanup = SessionLocal()
            cleanup.execute(delete(User).where(User.id == user_id))
            cleanup.commit()
            cleanup.close()

    def test_new_identity_with_an_email_already_on_file_can_sign_in(self, db_session, workspace_a):
        """Supabase can issue a new user id for an email we already store:
        someone deletes their account and signs up again, or takes over an
        address another user changed away from. Identity is the id, so this
        must not fail on the stored copy of the email (it was a 500 on every
        request, locking that person out)."""
        taken = workspace_a["user"].email
        newcomer = uuid.uuid4()

        user = auth._upsert_user(db_session, newcomer, taken)

        assert user.id == newcomer and user.email == taken
        assert db_session.get(User, workspace_a["user"].id) is not None

    def test_new_users_email_is_not_logged(self, db_session, caplog):
        caplog.set_level(logging.DEBUG, logger="app.auth")
        user_id = uuid.uuid4()
        email = "private.person@example.test"

        user = auth._upsert_user(db_session, user_id, email)

        assert user.id == user_id and user.email == email
        assert "Created new user" in caplog.text
        assert str(user_id) in caplog.text
        assert email not in caplog.text

    def test_changed_email_is_still_updated(self, db_session, workspace_a):
        user = workspace_a["user"]
        updated = auth._upsert_user(db_session, user.id, "renamed@test.com")
        assert updated.id == user.id
        assert updated.email == "renamed@test.com"


# ── API docs ────────────────────────────────────────────────────────────────

class TestApiDocsAreLocalOnly:
    def test_production_serves_no_docs_or_schema(self):
        from app.main import api_docs_paths

        prod = Settings(_env_file=None, app_env="production")
        assert api_docs_paths(prod) == {"docs_url": None, "openapi_url": None}

    def test_development_keeps_them(self, client):
        assert client.get("/docs").status_code == 200
        assert client.get("/openapi.json").status_code == 200
