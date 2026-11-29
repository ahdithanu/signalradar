"""Account status — PATCH /accounts/{id} saves the pipeline status a user picks.

The dashboard dropdown is the only writer. These tests pin the contract it
relies on: the four statuses are accepted and survive a re-read, anything else
is rejected without touching the row, and one workspace can never change
another workspace's account.
"""

import uuid

import pytest
from sqlalchemy import select

from app.auth import WorkspaceContext, get_workspace_context
from app.main import app
from app.models.account import Account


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


def _stored_status(db_session, account_id) -> str:
    """Status as the database has it, bypassing anything cached on the session."""
    db_session.expire_all()
    return db_session.scalar(select(Account.status).where(Account.id == account_id))


def _dashboard_status(client, account_id) -> str:
    rows = client.get("/accounts/dashboard").json()["data"]
    return next(r["status"] for r in rows if r["id"] == str(account_id))


class TestStatusIsSaved:
    @pytest.mark.parametrize(
        "start, target",
        [
            ("New", "Reviewing"),
            ("Reviewing", "Ready for Outreach"),
            ("Ready for Outreach", "Dismissed"),
            ("Dismissed", "New"),
        ],
    )
    def test_each_status_is_accepted_and_shown_on_the_dashboard(
        self, as_workspace_a, db_session, account_in_a, start, target
    ):
        account_in_a.status = start
        db_session.flush()

        resp = as_workspace_a.patch(
            f"/accounts/{account_in_a.id}", json={"status": target}
        )

        assert resp.status_code == 200
        assert resp.json() == {
            "data": {"id": str(account_in_a.id), "status": target}
        }
        assert _dashboard_status(as_workspace_a, account_in_a.id) == target

    def test_change_is_committed_not_just_pending_on_the_session(
        self, as_workspace_a, db_session, account_in_a
    ):
        # Commit the fixture row so the rollback below can only discard what
        # the endpoint left uncommitted. (The fixture's outer transaction still
        # rolls everything back at teardown.)
        db_session.commit()

        resp = as_workspace_a.patch(
            f"/accounts/{account_in_a.id}", json={"status": "Reviewing"}
        )
        assert resp.status_code == 200

        # A request's session is closed without a commit in production
        # (app.db.get_db), which discards anything the route did not commit.
        db_session.rollback()
        assert _stored_status(db_session, account_in_a.id) == "Reviewing"

    def test_setting_the_current_status_again_succeeds(
        self, as_workspace_a, db_session, account_in_a
    ):
        resp = as_workspace_a.patch(
            f"/accounts/{account_in_a.id}", json={"status": "New"}
        )

        assert resp.status_code == 200
        assert _stored_status(db_session, account_in_a.id) == "New"


class TestBadInputIsRejected:
    @pytest.mark.parametrize(
        "body",
        [
            {"status": "Banana"},
            {"status": "reviewing"},  # statuses are case-sensitive
            {"status": ""},
            {"status": None},
            {},
        ],
    )
    def test_invalid_status_is_rejected_and_nothing_changes(
        self, as_workspace_a, db_session, account_in_a, body
    ):
        resp = as_workspace_a.patch(f"/accounts/{account_in_a.id}", json=body)

        assert resp.status_code == 422
        assert _stored_status(db_session, account_in_a.id) == "New"

    def test_fields_other_than_status_are_refused_not_silently_ignored(
        self, as_workspace_a, db_session, account_in_a
    ):
        resp = as_workspace_a.patch(
            f"/accounts/{account_in_a.id}",
            json={"status": "Reviewing", "name": "Renamed"},
        )

        assert resp.status_code == 422
        db_session.expire_all()
        account = db_session.get(Account, account_in_a.id)
        assert (account.name, account.status) == ("Acme Corp (A)", "New")

    def test_unknown_account_returns_404(self, as_workspace_a):
        resp = as_workspace_a.patch(
            f"/accounts/{uuid.uuid4()}", json={"status": "Reviewing"}
        )

        assert resp.status_code == 404


class TestTenantIsolation:
    def test_account_in_another_workspace_is_not_found_and_not_changed(
        self, as_workspace_a, db_session, account_in_b
    ):
        resp = as_workspace_a.patch(
            f"/accounts/{account_in_b.id}", json={"status": "Dismissed"}
        )

        assert resp.status_code == 404
        assert _stored_status(db_session, account_in_b.id) == "New"
