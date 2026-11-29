"""Ingestion safety — dry runs must not write, and one bad feed item must not
take down the rest of the run.
"""

import uuid
from datetime import datetime, timezone, timedelta

from sqlalchemy import select

from app.ingestion.extractors.feed_base import FeedItem
from app.ingestion.feed_runner import run_feed
from app.ingestion.normalizers.ma_funding import MaFundingNormalizer
from app.ingestion.normalizers.positioning import PositioningNormalizer
from app.ingestion.runner import register_normalizer, run_normalization
from app.models.account import Account
from app.models.ingestion_run import IngestionRun
from app.models.raw_event import RawEvent
from app.models.signal import Signal


def _pending_website_event(db_session, account) -> RawEvent:
    """A website_change event that the positioning normalizer turns into a signal."""
    event = RawEvent(
        workspace_id=account.workspace_id,
        account_id=account.id,
        event_type="website_change",
        raw_payload={
            "page_type": "pricing",
            "current_text": "Contact sales for enterprise pricing",
            "previous_text": "Start free today",
            "changed_sections": ["hero"],
            "extracted_keywords": ["contact sales", "enterprise"],
            "change_significance": "high",
            "diff_percentage": 0.6,
        },
        external_id=f"test:{uuid.uuid4()}",
        occurred_at=datetime.now(timezone.utc) - timedelta(days=2),
        status="pending",
    )
    db_session.add(event)
    # Pending events are committed rows in real life; commit so the dry run's
    # rollback has nothing of ours to discard. (The fixture's outer transaction
    # still rolls everything back at teardown.)
    db_session.commit()
    return event


class TestNormalizationDryRun:
    def test_dry_run_leaves_pending_events_pending(self, db_session, account_in_a):
        register_normalizer("website_change", PositioningNormalizer())
        event = _pending_website_event(db_session, account_in_a)

        stats = run_normalization(db_session, event_type="website_change", dry_run=True)

        assert stats["signals_created"] >= 1  # reported, not written
        db_session.expire_all()
        assert db_session.get(RawEvent, event.id).status == "pending"
        assert db_session.scalar(
            select(Signal.id).where(Signal.raw_event_id == event.id)
        ) is None

    def test_real_run_processes_the_event(self, db_session, account_in_a):
        register_normalizer("website_change", PositioningNormalizer())
        event = _pending_website_event(db_session, account_in_a)

        run_normalization(db_session, event_type="website_change", dry_run=False)

        db_session.expire_all()
        assert db_session.get(RawEvent, event.id).status == "processed"
        signal = db_session.scalar(select(Signal).where(Signal.raw_event_id == event.id))
        assert signal is not None
        assert signal.type == "positioning_shift"


class _StaticFeed:
    def __init__(self, items: list[FeedItem]):
        self._items = items

    def extract(self) -> list[FeedItem]:
        return self._items


def _ma_item(external_id: str, name: str, ticker: str | None) -> FeedItem:
    tx_date = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%d")
    return FeedItem(
        external_id=external_id,
        ticker=ticker,
        company_name=name,
        event_type="ma_activity",
        raw_payload={
            "role": "acquirer",
            "symbol": ticker or "",
            "companyName": name,
            "targetedCompanyName": "Target Co",
            "targetedSymbol": "TGT",
            "transactionDate": tx_date,
        },
        occurred_at=datetime.now(timezone.utc) - timedelta(days=3),
    )


class TestFeedItemIsolation:
    def test_one_failing_item_does_not_poison_the_run(self, db_session, workspace_a):
        ws_id = workspace_a["workspace"].id
        suffix = uuid.uuid4().hex[:8]
        items = [
            _ma_item(f"t_{suffix}_1", f"Good One {suffix}", None),
            # accounts.name is VARCHAR(255) — this insert fails at the database
            _ma_item(f"t_{suffix}_2", "X" * 400, None),
            _ma_item(f"t_{suffix}_3", f"Good Two {suffix}", None),
        ]

        stats = run_feed(
            db=db_session,
            workspace_id=ws_id,
            extractor=_StaticFeed(items),
            normalizer=MaFundingNormalizer(),
            feed_type="test_feed",
        )

        assert stats["status"] == "completed"
        assert stats["errors"] == 1
        assert stats["signals_created"] == 2
        assert stats["accounts_created"] == 2

        names = set(db_session.scalars(
            select(Account.name).where(Account.workspace_id == ws_id)
        ).all())
        assert names == {f"Good One {suffix}", f"Good Two {suffix}"}

        # The observability row survived and matches what was returned
        run = db_session.scalar(
            select(IngestionRun).where(
                IngestionRun.workspace_id == ws_id,
                IngestionRun.feed_type == "test_feed",
            )
        )
        assert run is not None
        assert run.status == "completed"
        assert run.errors == 1
        assert run.signals_created == 2
