"""The ingest CLI only offers pipelines it can actually run."""

import sys

import pytest

from app.ingestion import runner
from app.jobs import ingest


@pytest.fixture
def empty_registry(monkeypatch):
    """Isolate the module-level registries so other tests are unaffected."""
    monkeypatch.setattr(runner, "_EXTRACTORS", {})
    monkeypatch.setattr(runner, "_NORMALIZERS", {})


@pytest.mark.parametrize("simulate", [True, False])
def test_every_pipeline_type_has_an_extractor_and_normalizer(empty_registry, simulate):
    ingest._register_all(simulate=simulate)

    for pipeline, (source_type, event_type) in ingest.PIPELINE_MAP.items():
        assert source_type in runner._EXTRACTORS, pipeline
        assert event_type in runner._NORMALIZERS, pipeline


def test_funding_normalizer_stays_registered_without_a_funding_pipeline(empty_registry):
    # Pending funding_round events can still be normalized with --normalize-only.
    ingest._register_all()

    assert "funding" not in ingest.PIPELINE_MAP
    assert "funding_round" in runner._NORMALIZERS


def test_retired_funding_type_is_a_usage_error(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["ingest", "--type", "funding"])

    with pytest.raises(SystemExit) as exc:
        ingest.main()

    assert exc.value.code == 2  # argparse usage error, before any DB access
    assert "invalid choice: 'funding'" in capsys.readouterr().err
