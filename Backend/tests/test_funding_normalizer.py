"""Funding normalizer — source-agnostic, with safe fallbacks for bad payloads.

No extractor emits funding_round events since the Crunchbase extractor was
retired (ADR 0009). These cases used to be exercised only by hand through the
simulated Crunchbase fixture; they are kept here because the next funding
source (SEC Form D) will feed this normalizer.
"""

import uuid
from datetime import datetime, timezone

import pytest

from app.ingestion.normalizers.base import SkipEvent
from app.ingestion.normalizers.funding import FundingNormalizer
from app.models.raw_event import RawEvent

FETCHED = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
ANNOUNCED = datetime(2026, 11, 20, tzinfo=timezone.utc)


def _event(payload, *, occurred_at=ANNOUNCED, event_type="funding_round") -> RawEvent:
    # Transient object: the normalizer never touches the database.
    return RawEvent(
        id=uuid.uuid4(),
        workspace_id=uuid.uuid4(),
        account_id=uuid.uuid4(),
        event_type=event_type,
        raw_payload=payload,
        occurred_at=occurred_at,
        fetched_at=FETCHED,
    )


def _full_payload(**overrides) -> dict:
    payload = {
        "round_type": "series_a",
        "money_raised_usd": 18_000_000,
        "announced_on": "2026-11-20",
        "lead_investors": ["Example Ventures"],
    }
    payload.update(overrides)
    return payload


class TestFundingNormalizer:
    def test_full_payload_becomes_a_funding_signal(self):
        result = FundingNormalizer().normalize(_event(_full_payload()))

        assert result.signal_type == "funding"
        assert result.title == "Raised $18M Series A"
        assert result.summary == (
            "Led by Example Ventures. "
            "Entering rapid scaling phase and likely expanding GTM team."
        )
        assert result.occurred_at == ANNOUNCED

    def test_ignores_events_of_other_types(self):
        event = _event(_full_payload(), event_type="website_change")
        assert FundingNormalizer().normalize(event) is None

    def test_missing_round_type_uses_generic_title_and_summary(self):
        result = FundingNormalizer().normalize(
            _event(_full_payload(round_type=None, lead_investors=[]))
        )
        assert result.title == "Raised $18M funding round"
        assert result.summary == "New funding may signal expansion and hiring."

    @pytest.mark.parametrize("amount", [None, "not-a-number", -5_000_000, 0])
    def test_unusable_amount_is_shown_as_undisclosed(self, amount):
        result = FundingNormalizer().normalize(
            _event(_full_payload(round_type="seed", money_raised_usd=amount))
        )
        assert result.title == "Raised undisclosed amount Seed"

    def test_empty_investor_entries_are_dropped(self):
        result = FundingNormalizer().normalize(
            _event(_full_payload(lead_investors=[None, "", 42, "Real Fund"]))
        )
        assert result.summary.startswith("Led by Real Fund. ")

    def test_payload_with_no_signal_fields_is_skipped(self):
        empty = {
            "round_type": None,
            "money_raised_usd": None,
            "announced_on": "  ",
            "lead_investors": [],
            "source": "any",  # metadata alone carries no signal
        }
        with pytest.raises(SkipEvent, match="Empty funding payload"):
            FundingNormalizer().normalize(_event(empty))

    def test_non_dict_payload_is_skipped(self):
        with pytest.raises(SkipEvent, match="Invalid payload type"):
            FundingNormalizer().normalize(_event(["not", "a", "dict"]))

    def test_announced_on_is_used_when_occurred_at_is_missing(self):
        result = FundingNormalizer().normalize(
            _event(_full_payload(announced_on="2026-10-05"), occurred_at=None)
        )
        assert result.occurred_at == datetime(2026, 10, 5, tzinfo=timezone.utc)

    def test_malformed_date_falls_back_to_fetched_at(self):
        result = FundingNormalizer().normalize(
            _event(_full_payload(announced_on="not-a-date"), occurred_at=None)
        )
        assert result.occurred_at == FETCHED
