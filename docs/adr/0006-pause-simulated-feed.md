# 0006. No simulated data in production; the feed cron becomes a keepalive

- Status: Accepted (decision D2 of the Phase 0 roadmap)
- Date: 2026-11-29

## Context

Render's daily cron ran `python -m app.jobs.daily_feed` without `--real`, so
production ingested *simulated* M&A data every day. The simulated dates move
with the run date, so the same fake deals re-entered as new events and
duplicate signals appeared about every 8 days. The real FMP feed covers M&A
among public companies, which doesn't fit the UA Consulting customer
profile (industrial distributors, local businesses).

The same job also pings Supabase's auth health endpoint every day, because
free Supabase projects pause after about a week without activity.
Suspending the cron would stop that ping too.

## Options considered

1. Switch the cron to `--real`.
2. Suspend the cron in Render.
3. Keep the cron, but have the job refuse simulated ingestion when
   `APP_ENV=production`: it still sends the keepalive and exits 0.

## Decision

Option 3. It stops fake data immediately with a code change rather than a
dashboard setting, keeps the Supabase project awake, and needs no manual
step. A test asserts that in production without `--real` the job pings
Supabase and never touches the database.

## Consequences

- Production gets no new feed data until Phase 1 adds real sources for the
  target profile.
- Simulated rows already in the production database (system workspace
  `cccccccc-…`) stay there. No real user can see that workspace, and
  deleting production data needs your explicit go-ahead.
- `python -m app.jobs.daily_feed` still runs simulated data locally and in
  tests.
