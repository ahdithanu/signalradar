# Deployment

## What runs where

| Piece | Where | Configured in |
|---|---|---|
| API (`signal-radar-api`) | Render free web service, Oregon | `render.yaml`, plus `DATABASE_URL` in the Render dashboard |
| Frontend (`signal-radar-app`) | Render free web service (Docker), Oregon | `render.yaml` |
| Postgres | Neon Free, AWS US West 2 (Oregon), Postgres 18 | Neon console |
| Daily feed | GitHub Actions, daily at 06:17 UTC | `.github/workflows/daily-feed.yml`, plus repository secrets |
| Sign-in | Supabase | Supabase dashboard |

Local development is unchanged: `docker-compose.yml` runs its own Postgres.

## Render Blueprint rules

`render.yaml` is a Render Blueprint that auto-syncs from `main`. Render's docs
(https://render.com/docs/infrastructure-as-code, https://render.com/docs/blueprint-spec)
say:

- An env var set with `fromDatabase` is reset to the database's value on every
  sync. That is why `DATABASE_URL` is `sync: false`: Render ignores
  `sync: false` vars on existing services, so the dashboard value stays.
- Removing a service or database from `render.yaml` does not delete it. It
  keeps running, and billing, until you delete it in the dashboard.
- Deleting a resource by hand while it is still in `render.yaml` makes the next
  sync recreate it.

## Database

- **Migrations:** the API's build command runs `alembic upgrade head` against
  `DATABASE_URL` on every deploy. A new, empty database gets its tables on
  the first deploy.
- **Connection string:** use Neon's **direct** connection string, not the
  `-pooler` one. Neon says schema migrations and `pg_dump`/`pg_restore` need a
  direct connection. The API is one long-running process with at most 15
  connections (pool of 5 plus 10 overflow, `Backend/app/db.py`). Neon's
  smallest compute (0.25 CU) allows 112.
- **Neon Free limits that matter** (https://neon.com/docs/introduction/plans):
  - 1 GB storage per project.
  - 100 compute-hours a month. That is 400 hours at 0.25 CU, so cap the
    compute at 0.25 CU. A month is about 730 hours, so a compute that never
    sleeps would run out.
  - The compute sleeps after 5 idle minutes and this can't be turned off. The
    first query after a quiet spell is slower. `pool_pre_ping=True` replaces
    connections that went stale while it slept.
  - 6 hours of restore history and 1 manual snapshot.
  - 5 GB of outbound transfer a month. Over that, Neon suspends the compute.

## Daily feed (GitHub Actions)

The workflow runs `python -m app.jobs.daily_feed`, the command the Render cron
ran. It also sends the Supabase keepalive ping.

- **Secrets** (repo Settings → Secrets and variables → Actions):
  - `DATABASE_URL`: the Neon direct connection string, the same value the API has.
  - `SUPABASE_URL`: the same value the API has.
  The job fails at its first step with a clear error if either is missing.
- **Manual run:** Actions → Daily feed → Run workflow.
- **Failures:** GitHub sends failure notices for scheduled runs to whoever
  last changed the `cron` line, if their notification settings allow it.
- **60-day rule:** in a public repository, GitHub turns schedules off after 60
  days without repository activity. The keepalive ping stops with it, and a
  free Supabase project pauses after about a week without traffic. If that
  happens, turn the workflow back on from the Actions tab.
- **Logs are public**, because the repository is public. The job logs run
  counts; GitHub masks secret values.

## Moving off Render Postgres (one-time)

The Render database (`signal-radar-pg`) held only simulated feed data: the
system user, the shared feed workspace, and rows from the simulated extractor.
So Neon starts empty and Alembic creates the tables. The old rows stay in the
Render database until it is deleted.

Do these in order. Steps 3 and 4 go back to back.

1. **Create the Neon project.**
   - Region AWS US West 2 (Oregon), Postgres 18.
   - Cap the compute at 0.25 CU.
   - Copy the direct connection string. It ends with
     `?sslmode=require&channel_binding=require`.
2. **Add the two repository secrets** above.
3. **Merge the pull request that adds this file.** Render syncs the Blueprint.
   The API keeps its current `DATABASE_URL`, which still points at the Render
   database. The Render cron and database keep running, now outside the
   Blueprint. The workflow doesn't create tables, so a scheduled run that
   lands before step 4 fails with "relation does not exist". That is
   expected; don't run it by hand until step 4 has deployed.
4. **Point the API at Neon.**
   - Render → `signal-radar-api` → Environment → set `DATABASE_URL` to the
     Neon string → Save, rebuild and deploy.
   - The build runs `alembic upgrade head` on Neon.
   - Check that `/health` and the app load.
5. **Run the daily feed once by hand** (Actions → Daily feed → Run workflow),
   and check that it passes.
6. **Suspend the Render cron** `signal-radar-daily-feed`. This can be undone.
7. **After a week of passing runs, delete** the Render cron and
   `signal-radar-pg`. This can't be undone.

### Rollback

This works until `signal-radar-pg` is deleted:

1. In Render, set the API's `DATABASE_URL` back to the Render database's
   internal connection string (`signal-radar-pg` → Connect), then Save,
   rebuild and deploy.
2. Resume the Render cron.
3. Turn off the Daily feed workflow (Actions → Daily feed → Disable workflow),
   so the job stops writing to Neon.

Rows written to Neon after the switch are not copied back.
