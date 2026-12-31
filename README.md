# Signal Radar

GTM signal intelligence: ingest company signals (funding, M&A, positioning
shifts), score accounts with explainable rules, and surface who to contact now.

```
Backend/    FastAPI + SQLAlchemy + Alembic (Postgres), ingestion jobs
Frontend/   React + Vite + Tailwind, Supabase Auth
docs/v2/    V2 audit, architecture and roadmap (current)
docs/adr/   Architecture decision records (current)
docs/*.md   v1 build notes (historical)
render.yaml Render blueprint: API, frontend, daily-feed cron, Postgres
.github/    CI: backend tests and migrations, dependency audits, frontend checks, Docker builds
```

## Run locally

### Everything in Docker

```sh
docker compose up --build
```

API on http://localhost:8000 (docs at `/docs`), frontend on http://localhost:8080.
The backend container applies migrations on start and, outside production,
seeds a demo workspace.

### Backend by hand

```sh
docker compose up -d db
cd Backend
cp .env.example .env
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload
```

Authentication is **on by default**. `.env.example` sets `AUTH_ENABLED=false`
for local work, which serves every request as a built-in dev user and
workspace. That setting is only accepted when `APP_ENV` is `development` or
`test`; the API refuses to start with it anywhere else
([ADR 0003](docs/adr/0003-fail-closed-auth-and-roles.md)).

### Frontend by hand

```sh
cd Frontend
nvm use                      # Node 20, from .nvmrc
cp .env.example .env.local   # set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY
npm ci --legacy-peer-deps
npm run dev
```

The UI always signs in through Supabase, so the two `VITE_SUPABASE_*` values
are required even when the backend runs with `AUTH_ENABLED=false`. Leave
`VITE_API_URL` empty in dev — Vite proxies API paths to `localhost:8000`.

## Dependencies

- **Python:** `Backend/requirements.in` lists direct dependencies;
  `requirements.txt` is a hash-locked file generated from it. Never edit the
  lock by hand. The regeneration command is in
  [ADR 0002](docs/adr/0002-python-dependency-locking.md).
- **Node:** `package-lock.json` is the only lockfile; install with `npm ci`.

## Ingestion jobs

```sh
cd Backend
python -m app.jobs.daily_feed            # M&A feed, simulated data (refused in production)
python -m app.jobs.daily_feed --real     # real FMP data (needs FMP_API_KEY)
python -m app.jobs.ingest --type funding --simulate
python -m app.jobs.validate_feed_quality
```

Add `--dry-run` to preview a run without writing. In production the daily
cron only sends the Supabase keepalive until real sources exist
([ADR 0006](docs/adr/0006-pause-simulated-feed.md)).

## Tests and CI

```sh
cd Backend && pytest          # needs Postgres at DATABASE_URL; writes rows — use a disposable DB
cd Frontend && npm test
```

The test configuration sets `APP_ENV=test` and `AUTH_ENABLED=false` itself.
CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs on every pull
request:
- backend tests with a coverage floor;
- migrations up, down, up, plus a model drift check;
- `pip-audit`;
- frontend type check, lint, tests and build;
- `npm audit` (high severity);
- both Docker image builds.

## Operations

- **Logs:** one JSON object per line (`LOG_FORMAT=json`, or `text` locally).
  Every line carries the request's `request_id`, which is also returned in
  the `X-Request-Id` response header. Tokens, keys, passwords and email
  addresses are redacted ([ADR 0008](docs/adr/0008-structured-logging.md)).
- **Limits:** per user, `RATE_LIMIT_PER_MINUTE` (default 240, then 429 with
  `Retry-After`). Request bodies over `MAX_REQUEST_BODY_BYTES` (default 1 MiB)
  get 413 ([ADR 0004](docs/adr/0004-request-limits.md)).
- **Health:** `GET /health` is a liveness check and returns 200 without
  touching the database, so Render's health checks (every few seconds) don't
  keep Neon awake. The API checks the database once at startup and refuses to
  start if it is unreachable, so a bad `DATABASE_URL` fails the deploy.

## Scoring

`Backend/app/services/scoring.py`: each signal contributes
`type weight x recency multiplier x freshness bonus`; an account's score is
the sum, and the per-signal contributions are returned by the API. The score
ranks accounts; it is not a probability.
