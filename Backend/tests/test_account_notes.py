"""Account notes — GET/POST /accounts/{id}/notes keep what a user writes in the
account drawer.

These tests pin the contract the drawer relies on: a note comes back with its
author and time, the list is per account and oldest-first, bad bodies are
rejected without writing anything, the write is committed, and one workspace
can neither read nor add notes on another workspace's account. The last group
checks the table's own guarantees, since the migration defines them.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.auth import WorkspaceContext, get_workspace_context
from app.main import app
from app.models.account import Account
from app.models.user import User


@pytest.fixture()
def as_workspace_a(client, db_session, workspace_a):
    """The test client, authenticated as workspace A's owner."""
    app.dependency_overrides[get_workspace_context] = lambda: WorkspaceContext(
        user=workspace_a["user"],
        workspace_id=workspace_a["workspace"].id,
        role="owner",
        db=db_session,
    )
    return client  # the `client` fixture clears the overrides at teardown


def _note_model():
    # Imported lazily so the API tests can fail on behaviour, not on import,
    # while the model does not exist yet.
    from app.models.account_note import AccountNote

    return AccountNote


def _seed_note(db_session, account, body, created_at, author=None):
    note = _note_model()(
        workspace_id=account.workspace_id,
        account_id=account.id,
        author_id=author.id if author else None,
        body=body,
        created_at=created_at,
        updated_at=created_at,
    )
    db_session.add(note)
    db_session.flush()
    return note


def _stored_bodies(db_session, account_id) -> list[str]:
    """Note bodies as the database has them, bypassing the session cache."""
    db_session.expire_all()
    AccountNote = _note_model()
    return list(
        db_session.scalars(
            select(AccountNote.body)
            .where(AccountNote.account_id == account_id)
            .order_by(AccountNote.created_at)
        )
    )


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


class TestAddingANote:
    def test_note_is_returned_with_its_author_and_time(
        self, as_workspace_a, workspace_a, account_in_a
    ):
        before = datetime.now(timezone.utc)

        resp = as_workspace_a.post(
            f"/accounts/{account_in_a.id}/notes",
            json={"body": "Spoke to their VP Sales, budget opens in Q1."},
        )

        assert resp.status_code == 201
        note = resp.json()["data"]
        uuid.UUID(note["id"])  # a real id, not a placeholder
        assert note["accountId"] == str(account_in_a.id)
        assert note["body"] == "Spoke to their VP Sales, budget opens in Q1."
        assert note["author"] == {
            "id": str(workspace_a["user"].id),
            "name": "User A",
        }
        created = _parse(note["createdAt"])
        assert created.tzinfo is not None
        assert before - timedelta(seconds=5) <= created <= datetime.now(timezone.utc)

    def test_surrounding_whitespace_is_trimmed(self, as_workspace_a, db_session, account_in_a):
        resp = as_workspace_a.post(
            f"/accounts/{account_in_a.id}/notes", json={"body": "  \n call back Tuesday \n "}
        )

        assert resp.status_code == 201
        assert resp.json()["data"]["body"] == "call back Tuesday"
        assert _stored_bodies(db_session, account_in_a.id) == ["call back Tuesday"]

    def test_non_ascii_text_is_stored_unchanged(self, as_workspace_a, db_session, account_in_a):
        text = "Café meeting — they’re keen 🚀 (München office)"

        resp = as_workspace_a.post(f"/accounts/{account_in_a.id}/notes", json={"body": text})

        assert resp.status_code == 201
        assert resp.json()["data"]["body"] == text
        assert _stored_bodies(db_session, account_in_a.id) == [text]

    def test_a_note_of_exactly_5000_characters_is_accepted(
        self, as_workspace_a, db_session, account_in_a
    ):
        resp = as_workspace_a.post(
            f"/accounts/{account_in_a.id}/notes", json={"body": "x" * 5000}
        )

        assert resp.status_code == 201
        assert _stored_bodies(db_session, account_in_a.id) == ["x" * 5000]

    def test_author_falls_back_to_email_when_there_is_no_display_name(
        self, as_workspace_a, db_session, workspace_a, account_in_a
    ):
        workspace_a["user"].display_name = None
        db_session.flush()

        resp = as_workspace_a.post(f"/accounts/{account_in_a.id}/notes", json={"body": "hi"})

        assert resp.status_code == 201
        assert resp.json()["data"]["author"]["name"] == "user_a@test.com"

    def test_note_is_committed_not_just_pending_on_the_session(
        self, as_workspace_a, db_session, account_in_a
    ):
        # Commit the fixture rows so the rollback below can only discard what
        # the endpoint left uncommitted. (The fixture's outer transaction still
        # rolls everything back at teardown.)
        db_session.commit()

        resp = as_workspace_a.post(
            f"/accounts/{account_in_a.id}/notes", json={"body": "Keep me"}
        )
        assert resp.status_code == 201

        # A request's session is closed without a commit in production
        # (app.db.get_db), which discards anything the route did not commit.
        db_session.rollback()
        assert _stored_bodies(db_session, account_in_a.id) == ["Keep me"]


class TestListingNotes:
    def test_lists_only_that_accounts_notes_oldest_first(
        self, as_workspace_a, db_session, workspace_a, account_in_a
    ):
        sibling = Account(
            id=uuid.uuid4(),
            workspace_id=account_in_a.workspace_id,
            name="Sibling Co",
            domain="sibling-a.com",
            status="New",
        )
        db_session.add(sibling)
        db_session.flush()
        now = datetime.now(timezone.utc)
        author = workspace_a["user"]
        # Inserted newest-first so insertion order cannot pass for time order.
        _seed_note(db_session, account_in_a, "third", now - timedelta(hours=1), author)
        _seed_note(db_session, account_in_a, "first", now - timedelta(days=3), author)
        _seed_note(db_session, sibling, "other account", now - timedelta(days=2), author)
        _seed_note(db_session, account_in_a, "second", now - timedelta(days=1), author)

        resp = as_workspace_a.get(f"/accounts/{account_in_a.id}/notes")

        assert resp.status_code == 200
        notes = resp.json()["data"]
        assert [n["body"] for n in notes] == ["first", "second", "third"]
        assert {n["accountId"] for n in notes} == {str(account_in_a.id)}
        assert notes[0]["author"] == {"id": str(author.id), "name": "User A"}

    def test_account_without_notes_returns_an_empty_list(self, as_workspace_a, account_in_a):
        resp = as_workspace_a.get(f"/accounts/{account_in_a.id}/notes")

        assert resp.status_code == 200
        assert resp.json() == {"data": []}

    def test_note_added_through_the_api_is_listed(self, as_workspace_a, account_in_a):
        as_workspace_a.post(f"/accounts/{account_in_a.id}/notes", json={"body": "one"})
        as_workspace_a.post(f"/accounts/{account_in_a.id}/notes", json={"body": "two"})

        resp = as_workspace_a.get(f"/accounts/{account_in_a.id}/notes")

        assert [n["body"] for n in resp.json()["data"]] == ["one", "two"]


class TestBadInputIsRejected:
    @pytest.mark.parametrize(
        "body",
        [
            {"body": ""},
            {"body": "   \n\t "},  # whitespace only
            {"body": "x" * 5001},
            {"body": None},
            {"body": 42},
            {},
            {"body": "fine", "author": "someone else"},  # unknown field
        ],
        ids=["empty", "whitespace", "too-long", "null", "number", "missing", "extra-field"],
    )
    def test_invalid_note_is_rejected_and_nothing_is_stored(
        self, as_workspace_a, db_session, account_in_a, body
    ):
        resp = as_workspace_a.post(f"/accounts/{account_in_a.id}/notes", json=body)

        assert resp.status_code == 422
        assert _stored_bodies(db_session, account_in_a.id) == []

    def test_unknown_account_returns_404_for_list_and_add(self, as_workspace_a):
        missing = uuid.uuid4()

        assert as_workspace_a.get(f"/accounts/{missing}/notes").status_code == 404
        assert (
            as_workspace_a.post(f"/accounts/{missing}/notes", json={"body": "hi"}).status_code
            == 404
        )


class TestTenantIsolation:
    def test_another_workspaces_notes_cannot_be_read(
        self, as_workspace_a, db_session, workspace_b, account_in_b
    ):
        _seed_note(
            db_session, account_in_b, "B's secret",
            datetime.now(timezone.utc), workspace_b["user"],
        )

        resp = as_workspace_a.get(f"/accounts/{account_in_b.id}/notes")

        assert resp.status_code == 404
        assert "B's secret" not in resp.text

    def test_a_note_cannot_be_added_to_another_workspaces_account(
        self, as_workspace_a, db_session, account_in_b
    ):
        resp = as_workspace_a.post(
            f"/accounts/{account_in_b.id}/notes", json={"body": "intrusion"}
        )

        assert resp.status_code == 404
        assert _stored_bodies(db_session, account_in_b.id) == []


class TestTableGuarantees:
    def test_database_refuses_a_blank_body_even_without_the_api(
        self, db_session, account_in_a
    ):
        with pytest.raises(IntegrityError):
            with db_session.begin_nested():
                _seed_note(db_session, account_in_a, "   ", datetime.now(timezone.utc))

    def test_database_refuses_a_body_over_5000_characters(self, db_session, account_in_a):
        with pytest.raises(IntegrityError):
            with db_session.begin_nested():
                _seed_note(db_session, account_in_a, "x" * 5001, datetime.now(timezone.utc))

    def test_notes_are_deleted_with_their_account(self, db_session, account_in_a):
        _seed_note(db_session, account_in_a, "goes too", datetime.now(timezone.utc))
        account_id = account_in_a.id

        db_session.delete(account_in_a)
        db_session.flush()

        AccountNote = _note_model()
        db_session.expire_all()
        count = db_session.scalar(
            select(func.count()).select_from(AccountNote).where(
                AccountNote.account_id == account_id
            )
        )
        assert count == 0

    def test_note_survives_its_author_being_deleted_and_shows_no_author(
        self, as_workspace_a, db_session, account_in_a
    ):
        # A user wrote a note, then their user row was removed. The note stays;
        # the API reports no author instead of failing.
        author = User(id=uuid.uuid4(), email="leaver@test.com", display_name="Leaver")
        db_session.add(author)
        db_session.flush()
        _seed_note(db_session, account_in_a, "orphaned", datetime.now(timezone.utc), author)

        # A plain DELETE, so the database's ON DELETE rule does the work.
        db_session.execute(delete(User).where(User.id == author.id))
        db_session.expire_all()

        resp = as_workspace_a.get(f"/accounts/{account_in_a.id}/notes")

        assert resp.status_code == 200
        [note] = resp.json()["data"]
        assert (note["body"], note["author"]) == ("orphaned", None)
