# 0004. In-process per-user rate limits and a request-body cap

- Status: Accepted
- Date: 2026-11-29

## Context

No endpoint limited request rate or body size. On a free Render instance,
one client could exhaust the API. Once model calls exist (Phase 2), an
unbounded caller also becomes an unbounded bill.

## Options considered

1. A library such as slowapi, keyed by client IP.
2. A shared store (Redis) for limits across instances.
3. An in-process token bucket keyed by authenticated user, plus an ASGI
   body-size middleware.

## Decision

Option 3.
- **Rate:** each user gets `RATE_LIMIT_PER_MINUTE` requests (default 240) as
  a burst, refilling evenly. Going over returns 429 with `Retry-After`. The
  check runs in the auth dependencies, after the user is known.
- **Key:** the user ID, not the client IP. Behind Render's proxy every
  request arrives from the proxy, so IP limits would put all users in one
  bucket unless forwarded headers were trusted.
- **Body:** `MAX_REQUEST_BODY_BYTES` (default 1 MiB). A declared
  `Content-Length` over the cap is refused with 413 before reading. A
  chunked body is counted as it streams. The middleware sits inside CORS,
  so browsers still see the 413.

Option 2 was rejected because it adds infrastructure for a single instance.

## Consequences

- Limits are per API process. **If the API ever runs more than one
  instance, the effective limit multiplies; move to a shared store then.**
- Requests that fail authentication don't spend budget, so a flood of
  invalid tokens is limited only by JWT verification cost and the JWKS
  fetch throttle. Revisit with IP-based limits (trusting Render's forwarded
  header) in Phase 5.
- Phase 4 adds per-token limits for MCP clients on the same limiter.
