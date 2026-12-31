"""Correctness fixes from the V2 Phase 0 audit.

- Deduplication of raw events is per workspace: one tenant's ingestion must
  never block or reveal another tenant's.
- /health is a liveness check that never touches the database (security
  audit, 2026-12-31: Render calls it every few seconds, which kept the
  scale-to-zero database awake); the database is checked once at startup,
  so a deploy with a broken DATABASE_URL fails.
- The daily feed never writes simulated data into production, but still
  sends the Supabase keepalive ping the cron job exists for.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.db import get_db
from app.ingestion.extractors.base import ExtractedEvent
from app.ingestion.extractors.feed_base import FeedItem
from app.ingestion.feed_runner import run_feed
from app.ingestion.normalizers.ma_funding import MaFundingNormalizer
from app.ingestion.runner import register_extractor, run_extraction
from app.jobs import daily_feed
from app.main import app
from app.models.account_source import AccountSource
from app.models.raw_event import RawEvent
from app.models.signal import Signal


class _StaticFeed:
    def __init__(self, items):
        self._items = items

    def extract(self):
        return self._items


def _ma_item(external_id: str) -> FeedItem:
    when = datetime.now(timezone.utc) - timedelta(days=2)
    return FeedItem(
        external_id=external_id,
        ticker="SHRD",
        company_name="Shared Target Corp",
        event_type="ma_activity",
        raw_payload={
            "role": "acquirer",
            "symbol": "SHRD",
            "companyName": "Shared Target Corp",
            "targetedCompanyName": "Acquired Co",
            "targetedSymbol": "ACQ",
            "transactionDate": when.strftime("%Y-%m-%d"),
        },
        occurred_at=when,
    )


class TestDedupIsPerWorkspace:
    def test_same_feed_item_is_ingested_into_each_workspace(
        self, db_session, workspace_a, workspace_b
    ):
        external_id = f"fmp_ma:shared:{uuid.uuid4().hex[:8]}"

        stats = {}
        for name, ws in (("a", workspace_a), ("b", workspace_b)):
            stats[name] = run_feed(
                db=db_session,
                workspace_id=ws["workspace"].id,
                extractor=_StaticFeed([_ma_item(external_id)]),
                normalizer=MaFundingNormalizer(),
                feed_type="test_feed",
            )

        assert (stats["a"]["raw_events_created"], stats["b"]["raw_events_created"]) == (1, 1)
        assert stats["b"]["items_deduped"] == 0
        for ws in (workspace_a, workspace_b):
            signals = db_session.scalar(
                select(func.count(Signal.id)).where(
                    Signal.workspace_id == ws["workspace"].id
                )
            )
            assert signals == 1

    def test_same_item_twice_in_one_workspace_is_still_deduplicated(
        self, db_session, workspace_a
    ):
        external_id = f"fmp_ma:repeat:{uuid.uuid4().hex[:8]}"
        ws_id = workspace_a["workspace"].id

        for _ in range(2):
            last = run_feed(
                db=db_session,
                workspace_id=ws_id,
                extractor=_StaticFeed([_ma_item(external_id)]),
                normalizer=MaFundingNormalizer(),
                feed_type="test_feed",
            )

        assert last["items_deduped"] == 1
        stored = db_session.scalar(
            select(func.count(RawEvent.id)).where(
                RawEvent.workspace_id == ws_id, RawEvent.external_id == external_id
            )
        )
        assert stored == 1


class _SameEventForEverySource:
    """An extractor that reports one public event for every monitored source."""

    def __init__(self, external_id: str):
        self.external_id = external_id

    def extract(self, source):
        return [
            ExtractedEvent(
                account_source_id=source.id,
                account_id=source.account_id,
                event_type="website_change",
                raw_payload={"page_type": "pricing", "current_text": "Contact sales"},
                external_id=self.external_id,
            )
        ]


class TestAccountSourceDedupIsPerWorkspace:
    def test_one_run_stores_the_event_once_per_workspace(
        self, db_session, account_in_a, account_in_b
    ):
        source_type = f"test_src_{uuid.uuid4().hex[:8]}"  # isolates this test's sources
        for account in (account_in_a, account_in_b):
            db_session.add(AccountSource(
                workspace_id=account.workspace_id,
                account_id=account.id,
                source_type=source_type,
                source_url=f"https://{account.domain}/pricing",
            ))
        db_session.flush()
        register_extractor(source_type, _SameEventForEverySource(f"web:{uuid.uuid4().hex}"))

        first = run_extraction(db_session, source_type=source_type)
        second = run_extraction(db_session, source_type=source_type)

        assert (first["events_stored"], first["events_deduped"]) == (2, 0)
        assert (second["events_stored"], second["events_deduped"]) == (0, 2)


class _DeadSession:
    def execute(self, *args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))


class _DeadStartupSession(_DeadSession):
    def close(self):
        pass


class TestHealth:
    def test_returns_200(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

    def test_does_not_touch_the_database(self, client, monkeypatch):
        # Render calls /health every few seconds; a query here would keep
        # the scale-to-zero database awake whenever the API is.
        def no_queries(*args, **kwargs):
            raise AssertionError("/health ran a database query")

        app.dependency_overrides[get_db] = lambda: _DeadSession()
        monkeypatch.setattr("sqlalchemy.orm.Session.execute", no_queries)
        monkeypatch.setattr("sqlalchemy.engine.Connection.execute", no_queries)
        resp = client.get("/health")
        assert resp.status_code == 200

    def test_startup_fails_when_the_database_is_unreachable(self, monkeypatch):
        monkeypatch.setattr("app.main.SessionLocal", lambda: _DeadStartupSession())
        with pytest.raises(RuntimeError, match="database is unreachable"):
            with TestClient(app):
                pass


class TestDailyFeedInProduction:
    @pytest.fixture()
    def production_job(self, monkeypatch):
        calls = {"keepalive": 0}
        monkeypatch.setattr(daily_feed.settings, "app_env", "production")
        monkeypatch.setattr(
            daily_feed, "_keepalive_ping_supabase",
            lambda: calls.__setitem__("keepalive", calls["keepalive"] + 1),
        )

        def must_not_run(*args, **kwargs):
            raise AssertionError("simulated data must not reach the production database")

        monkeypatch.setattr(daily_feed, "run_feed", must_not_run)
        monkeypatch.setattr(daily_feed, "SessionLocal", must_not_run)
        return calls

    def test_simulated_feed_is_skipped_but_keepalive_still_runs(
        self, production_job, monkeypatch
    ):
        monkeypatch.setattr("sys.argv", ["daily_feed"])

        daily_feed.main()  # returns normally: exit code 0 for the cron

        assert production_job["keepalive"] == 1

    def test_simulated_dry_run_is_skipped_too(self, production_job, monkeypatch):
        monkeypatch.setattr("sys.argv", ["daily_feed", "--dry-run"])

        daily_feed.main()

        assert production_job["keepalive"] == 1
