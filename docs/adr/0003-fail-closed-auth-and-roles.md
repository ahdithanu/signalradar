# 0003. Authentication fails closed; the owner role is enforced

- Status: Accepted
- Date: 2026-11-29

## Context

`AUTH_ENABLED` defaulted to `false`, which serves every request as a
built-in dev user with access to the dev workspace. The only guard was a
startup check that ran when `APP_ENV` was exactly `production`. A staging or
preview deploy, or a production deploy with a typo in `APP_ENV`, would have
run with no authentication and no error.

Workspace members carry a role (`owner` or `member`), but no endpoint
checked it. Agents and MCP tools (Phase 2 and 4) will act on behalf of users,
so roles must mean something before they arrive.

## Options considered

1. Keep the default and document it.
2. Default `AUTH_ENABLED` to true, and refuse to start with it disabled
   outside an allowlist of environments.
3. Remove the dev mode entirely and require Supabase for local development.

## Decision

Option 2.
- `auth_enabled` defaults to `true`.
- `Settings.config_errors()` rejects `AUTH_ENABLED=false` unless `APP_ENV` is
  `development` or `test`, and keeps the existing production rules. The API
  startup raises, so uvicorn reports "Application startup failed" and exits
  non-zero. Verified against a real uvicorn process: exit code 3.
- `require_owner` is a FastAPI dependency. `GET /admin/ingestion-runs` uses
  it; members get 403. Its message deliberately omits the word "workspace",
  because the frontend treats a 403 that mentions the workspace as "you were
  removed" and resets the session.

Option 3 was rejected: local development and the test suite would need a
Supabase project or a fake identity provider, for no security gain while the
dev mode is confined to development and test.

## Consequences

- Local runs need `AUTH_ENABLED=false` set explicitly. `.env.example`,
  docker compose and the test configuration set it.
- Status and note writes stay open to every member. That is a product
  decision, revisited with the policy engine in Phase 4.
- Background jobs don't run the API startup and aren't affected; the cron
  sets `AUTH_ENABLED=false` harmlessly.
