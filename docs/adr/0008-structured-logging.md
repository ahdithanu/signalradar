# 0008. JSON logs with request IDs and redaction

- Status: Accepted
- Date: 2026-11-29

## Context

Logs were unstructured text from three separate `basicConfig` calls plus
uvicorn's own format. Nothing tied a log line to the request that produced
it, and nothing stopped secrets from being logged; an FMP API key had
already leaked into logs once through an httpx URL. Agent runs (Phase 2)
will multiply both the volume and the sensitivity of what gets logged.

## Options considered

1. A logging library (structlog, loguru).
2. OpenTelemetry logs and traces with a collector.
3. The standard `logging` module with one JSON formatter, a request-ID
   context variable and a redaction pass.

## Decision

Option 3. It needs no new dependency or infrastructure, and every existing
`logger.info(...)` call keeps working.

- `configure_logging()` installs one stdout handler for the API, uvicorn and
  all jobs. Format: `LOG_FORMAT=json` (default) or `text`.
- `RequestContextMiddleware` takes a safe incoming `X-Request-Id` or
  generates one. It echoes the ID in the response and stamps it on every
  record created during the request, including in worker threads. It also
  writes one `app.access` line per request: method, path without the query
  string, status and duration. uvicorn's access log is switched off.
- Both formatters redact bearer tokens, JWTs, `key=value` secrets, JSON
  secret fields, database URL passwords and email addresses, in messages and
  tracebacks.

OpenTelemetry was rejected for now: running a collector on the free tier
isn't justified yet. Phase 2 stores agent traces in Postgres; Phase 5 may
add OpenTelemetry export.

## Consequences

- Render's log view shows JSON lines; filter by `request_id` to follow one
  request.
- Redaction is a safety net, not permission: code must still avoid logging
  secrets and personal data. The email pattern also masks harmless
  addresses such as the dev user's.
- Logs leave the process only through Render's log stream. There is no
  retention policy yet (Phase 5).
