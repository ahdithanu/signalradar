# Signal Radar

GTM signal intelligence: ingest company signals (funding, M&A, positioning
shifts), score accounts with explainable rules, and surface who to contact now.

```
Backend/    FastAPI + SQLAlchemy + Alembic (Postgres), ingestion jobs
Frontend/   React + Vite + Tailwind, Supabase Auth
docs/       Architecture notes and audits (historical — check dates)
render.yaml Render blueprint: API, frontend, daily-feed cron, Postgres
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
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

`AUTH_ENABLED=false` (the default) serves every request as a built-in dev
user and workspace. Production refuses to start without `AUTH_ENABLED=true`
and `SUPABASE_URL`.

### Frontend by hand

```sh
cd Frontend
cp .env.example .env.local   # set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY
npm install --legacy-peer-deps
npm run dev
```

The UI always signs in through Supabase, so the two `VITE_SUPABASE_*` values
are required even when the backend runs with `AUTH_ENABLED=false`. Leave
`VITE_API_URL` empty in dev — Vite proxies API paths to `localhost:8000`.

## Ingestion jobs

```sh
cd Backend
python -m app.jobs.daily_feed            # M&A feed, simulated data
python -m app.jobs.daily_feed --real     # real FMP data (needs FMP_API_KEY)
python -m app.jobs.ingest --type funding --simulate
python -m app.jobs.validate_feed_quality
```

Add `--dry-run` to preview a run without writing.

## Tests

```sh
cd Backend && pytest          # needs Postgres at DATABASE_URL; writes rows — use a disposable DB
cd Frontend && npm test
```

## Scoring

`Backend/app/services/scoring.py`: each signal contributes
`type weight x recency multiplier x freshness bonus`; an account's score is
the sum, and the per-signal contributions are returned by the API.
