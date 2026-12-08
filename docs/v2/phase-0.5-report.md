# Phase 0.5 report: Foundation

| | |
|---|---|
| Date | 2026-11-29 |
| Branch | `v2/phase-0.5-foundation`, stacked on `fix/audit-status-notes` (PR #9) |
| Roadmap | [phase-0-audit-and-roadmap.md](phase-0-audit-and-roadmap.md) §6, Phase 0.5 |
| Status | Code complete and tested locally. **Not deployed.** Two items need you (below). |

## Scope delivered

| Roadmap item | Result |
|---|---|
| Commit outstanding audit, status and notes work through a PR | PR #9 (`fix/audit-status-notes`) |
| CI | `.github/workflows/ci.yml`: backend tests with a 63% coverage floor; migrations up → down → up plus drift check; `pip-audit`; frontend type check, lint, tests, build and `npm audit` (high); Docker builds; non-root image check. Actions pinned to commit SHAs. |
| Python dependency lock and security upgrades | Hash-locked `requirements.txt` from `requirements.in`; dev tools split out; FastAPI 0.165 / Starlette 1.10; python-dotenv 1.2.4; pytest 9.2 ([ADR 0002](../adr/0002-python-dependency-locking.md)) |
| Replace python-jose; check JWT issuer | PyJWT 2.15; issuer and required claims enforced; EdDSA bug fixed ([ADR 0001](../adr/0001-pyjwt-for-token-verification.md)) |
| Per-workspace dedup | Migration `ca46d3931e62`; both runners workspace-scoped ([ADR 0007](../adr/0007-per-workspace-evidence.md)) |
| `/health` 503 on DB outage | Done |
| Remove the fake probability; rename or remove `confidenceScore` | Both removed from the API, UI, exports and reports; the drawer explains the score |
| Cron data mode (D2) | No simulated data in production; the cron still sends the Supabase keepalive ([ADR 0006](../adr/0006-pause-simulated-feed.md)) |
| Auth fails closed; owner role; JWT issuer | [ADR 0003](../adr/0003-fail-closed-auth-and-roles.md) |
| Rate and body-size limits | [ADR 0004](../adr/0004-request-limits.md) |
| JSON logs, request IDs, redaction | [ADR 0008](../adr/0008-structured-logging.md) |
| Frontend advisories, unused deps, Bun lockfiles, Node pin | `npm audit fix`; zod, @hookform/resolvers, fast-png and @playwright/test removed; `.nvmrc` = 20 ([ADR 0005](../adr/0005-accepted-frontend-advisories.md)) |
| ADR folder; stale docs marked historical | `docs/adr/` with 8 records; banners on the 7 v1 docs |

## Test results (measured locally, 2026-11-29)

| Gate | Before Phase 0.5 | After |
|---|---|---|
| Backend tests | 81 passed | **131 passed** (50 new, 1 removed with the probability function) |
| Backend line coverage | 57% | **64%** |
| Migrations up / down / up, `alembic check` | Clean | Clean (including the new migration) |
| `pip-audit` (locked runtime and dev deps) | 11 advisories in 5 packages | **0** |
| Frontend tests | 39 passed | 39 passed |
| `tsc`, `eslint`, `vite build` | Clean, 0 errors | Clean, 0 errors (9 warnings, unchanged) |
| `npm audit --omit=dev` | 8 (6 high, 2 moderate) | **2 moderate, 0 high** (accepted in ADR 0005) |

**Also checked by hand:**
- **Uvicorn refuses to start** when authentication is disabled outside development (`APP_ENV=staging AUTH_ENABLED=false`). It exits with code 3 and states the reason.
- **Logging on a live process:** every line is JSON, the `X-Request-Id` round-trips, and a 1.1 MB POST gets 413.
- **Probability removed in the browser** (local API, dev auth): it appears nowhere in the UI, and the drawer's score equals the sum of its signal contributions.

**Not verified:**
- GitHub Actions has not run this workflow yet; it first runs when this branch is pushed.
- The Docker images were not built locally (no Docker daemon on this machine); CI builds them.
- No real Supabase login was tested with the new issuer check.
- Nothing has been deployed.

## Acceptance criteria

| Criterion (roadmap §6) | Status |
|---|---|
| CI required on `main` and green | Workflow added. **Making it required is a GitHub branch-protection setting for you.** Green depends on the first CI run. |
| Zero high-severity advisories in production deps, or each documented | Met: 0 high; 2 moderate documented |
| Tests prove per-workspace dedup, 503 health, owner-only admin | Met |
| No request or log line contains a token | Met for the redaction patterns tested (bearer, JWT, key=value, JSON fields, DB URL password, email) |
| UI shows no probability | Met (browser check) |

## Security considerations

- **Issuer check (highest-risk change):** if production uses a custom
  Supabase auth domain, every login fails until `SUPABASE_JWT_ISSUER` is set.
  Do one real login right after deploying.
- **Rate limits** are per API process and keyed by user. Unauthenticated
  floods are bounded only by JWT verification cost (ADR 0004).
- **Redaction** is a safety net. The email pattern also hides harmless
  addresses.
- **Roles:** writes to status and notes remain open to every workspace
  member. That is intended for now; Phase 4 revisits it with the policy
  engine.

## Known limitations

- TypeScript `strict` is still off. It wasn't in Phase 0.5's scope; enable it
  incrementally in Phase 1, file by file.
- Simulated rows already in the production database stay in the invisible
  system workspace (ADR 0006). Deleting them needs your go-ahead.
- `starlette.testclient` prints a deprecation notice recommending `httpx2`;
  harmless now, revisit at the next FastAPI upgrade.

## Needs you

1. **Move the repository out of iCloud-synced `~/Documents`**, for example
   to `~/Code/SignalRadar`. Local tooling hangs on evicted files, and the git
   index was damaged once.
2. **Review and merge PR #9, then this PR.** Merging deploys to Render. The
   API build runs two migrations on the production database (`0411477ef78f`
   adds `account_notes`; `ca46d3931e62` swaps a unique index). Both are
   additive or safe on existing data.
3. **After deploying:**
   - Sign in once to confirm the issuer check accepts real tokens.
   - Check that `/health` returns 200.
   - Optionally, make the CI checks required on `main` in GitHub settings.

## Next step

Phase 1: signal intelligence and evidence-first account intelligence. It
starts with decision D3 (data sources): your target-account CSV, plus
website and careers-page monitoring for those accounts, plus one news
source. Each needs its terms of use checked before any automated fetching.
