"""Scoring rules — deterministic, explainable, and stable at bucket edges."""

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta

from app.services.scoring import (
    compute_account_score,
    days_ago,
    enhance_why_now,
    opportunity_probability,
    recency_multiplier,
    signal_score_contribution,
)


def _at(days: int) -> datetime:
    # Half a day of slack so the test never straddles a day boundary mid-run.
    return datetime.now(timezone.utc) - timedelta(days=days, hours=12)


@dataclass
class _Sig:
    type: str
    occurred_at: datetime
    title: str = "t"


class TestSignalContribution:
    def test_fresh_funding_gets_full_weight_and_freshness_bonus(self):
        # 30 (weight) x 1.00 (recency) x 1.15 (freshness)
        assert signal_score_contribution("funding", _at(2)) == 34.5

    def test_contribution_decays_with_age(self):
        scores = [signal_score_contribution("funding", _at(d)) for d in (2, 12, 25, 40, 55, 90)]
        assert scores == sorted(scores, reverse=True)
        assert len(set(scores)) == len(scores)

    def test_old_signal_falls_to_type_floor(self):
        assert recency_multiplier("funding", _at(200)) == 0.15
        assert signal_score_contribution("funding", _at(200)) == 4.5

    def test_unknown_type_uses_default_weight_and_floor(self):
        # 10 (default weight) x 0.10 (default floor) x 1.15 (freshness)
        assert signal_score_contribution("made_up_type", _at(1)) == 1.1

    def test_future_dated_signal_is_treated_as_today(self):
        future = datetime.now(timezone.utc) + timedelta(days=3)
        assert days_ago(future) == 0
        assert signal_score_contribution("funding", future) == 34.5


class TestAccountScore:
    def test_no_signals_scores_zero(self):
        assert compute_account_score([]) == 0.0

    def test_score_is_sum_of_contributions(self):
        signals = [_Sig("funding", _at(2)), _Sig("hiring", _at(2))]
        expected = round(
            signal_score_contribution("funding", _at(2))
            + signal_score_contribution("hiring", _at(2)),
            1,
        )
        assert compute_account_score(signals) == expected

    def test_probability_is_capped_at_one(self):
        assert opportunity_probability(0) == 0.0
        assert opportunity_probability(42.5) == 0.42 or opportunity_probability(42.5) == 0.43
        assert opportunity_probability(250) == 1.0


class TestWhyNow:
    def test_passthrough_without_positioning_shift(self):
        assert enhance_why_now("stored", [_Sig("funding", _at(1))]) == "stored"
        assert enhance_why_now(None, []) is None

    def test_most_recent_positioning_shift_is_prefixed(self):
        signals = [
            _Sig("positioning_shift", _at(20), title="Older shift"),
            _Sig("positioning_shift", _at(3), title="Newer shift"),
        ]
        assert enhance_why_now("stored", signals) == (
            "Active positioning shift detected: Newer shift. stored"
        )
        assert enhance_why_now(None, signals) == (
            "Active positioning shift detected: Newer shift."
        )
