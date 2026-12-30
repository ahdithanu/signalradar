# 0009. Retire the Crunchbase extractor; keep the funding normalizer

- Status: Accepted (decision D3d of the Phase 1 data-source review,
  [`docs/v2/phase-1-data-sources.md`](../v2/phase-1-data-sources.md), which
  merges separately)
- Date: 2026-12-29

## Context

`python -m app.jobs.ingest --type funding` was the only funding pipeline. It
read `account_sources` rows with `source_type = 'crunchbase'` and called the
Crunchbase Basic API (`CRUNCHBASE_API_KEY`), or with `--simulate` a fixture
that produced Crunchbase-shaped rounds for the eight seed accounts.

That source can't be used for this product. Crunchbase
[no longer issues Basic API keys](https://data.crunchbase.com/docs/crunchbase-basic),
and its Enterprise licence covers internal research only: showing the data to
clients needs a separate per-end-user agreement. Phase 1 takes funding signals
from SEC EDGAR Form D filings instead, in a later change.

## Options considered

1. Leave the extractor in place, dormant without a key.
2. Remove the extractor, its simulated twin, the setting and the seed
   sources; keep the source-agnostic `FundingNormalizer`.
3. Remove all of that and the funding normalizer too.

## Decision

Option 2. Dormant code and a key setting suggest a source we can't use, and
invite someone to get a key under a licence that forbids this use. The
normalizer has no Crunchbase logic: it reads `round_type`,
`money_raised_usd`, `announced_on` and `lead_investors` from any
`funding_round` event, which is what a Form D extractor will emit. Removing it
would also make `--normalize-only` mark any pending `funding_round` events as
skipped ("No normalizer"), changing stored rows for no gain.

Removed: `app/ingestion/extractors/crunchbase.py`,
`app/ingestion/extractors/simulated.py` (it held only the simulated Crunchbase
extractor), the `funding` pipeline type, `crunchbase_api_key` and
`CRUNCHBASE_API_KEY`, and the eight Crunchbase entries in the dev seed. The
normalizer's edge cases, which only that fixture exercised (by hand), are now
unit tests (`tests/test_funding_normalizer.py`).

## Consequences

- `ingest --type funding` is now a usage error; `--type positioning` is the
  only pipeline type until the Form D extractor lands.
- No migration. `account_sources.source_type` is a free-text `VARCHAR(50)`
  with no enum or check constraint, so nothing in the schema names Crunchbase.
- Existing rows are left as they are. Databases seeded before this change keep
  eight `account_sources` rows with `source_type = 'crunchbase'` (ids
  `10000000-0000-0000-0000-00000000000N`), plus any raw events and signals
  made from them. They are inert: no extractor is registered for
  `crunchbase`, and extraction only reads the source type it is asked for.
  Signal evidence still reports `sourceType: "crunchbase"` for those signals,
  which is their true origin. Deleting them needs an explicit go-ahead.
- The seed never reuses those ids: it skips ids that already exist, so a new
  source with one of them would silently not be inserted.
- The dev seed runs only outside production, so production holds these rows
  only if it was ever started with a non-production `APP_ENV`. Not checked.
  A read-only check:
  `SELECT count(*) FROM account_sources WHERE source_type = 'crunchbase';`
- Settings reject unknown keys in `Backend/.env` (`extra="forbid"`). The empty
  line `CRUNCHBASE_API_KEY=` copied from the old example is still accepted,
  but a local `.env` with a value set now fails at startup with
  "crunchbase_api_key: Extra inputs are not permitted"; delete the line.
  Real environment variables (Render, Docker) are ignored either way, and
  `render.yaml` never set this one.
- If a licence that allows client display is ever signed, write a new
  extractor against the API of that time; the old one is in git history.
