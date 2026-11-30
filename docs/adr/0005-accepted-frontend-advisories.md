# 0005. Accept two moderate react-router 6 advisories for now

- Status: Accepted (revisit by the end of Phase 1)
- Date: 2026-11-29

## Context

At the Phase 0 audit, `npm audit --omit=dev` reported 8 advisories (6 high,
2 moderate) in production dependencies. A non-breaking `npm audit fix`,
plus removing the unused `zod`, cleared all of them except two moderate
ones:

- `react-router` / `react-router-dom` 6.x: "Arbitrary Constructor Injection
  via deserializeErrors() in React Router SSR Hydration"
  (GHSA-337j-9hxr-rhxg). The fix exists only in 7.x, a major upgrade.

## Options considered

1. Upgrade to React Router 7 now.
2. Accept the advisory, record why, and gate CI on high severity.

## Decision

Option 2. The advisory concerns deserializing server-rendered hydration
data. This app is a client-only SPA using `BrowserRouter`, with no server
rendering and no hydration data, so the affected code path is not used. A
major router upgrade touches every page and is better done with its own
tests than folded into a security sweep.

CI runs `npm audit --omit=dev --audit-level=high`, so any new high or
critical advisory fails the build.

## Consequences

- Two moderate advisories stay visible in `npm audit` output until the
  upgrade.
- Upgrade to React Router 7 during Phase 1, when the account intelligence
  and evidence pages add routes anyway.
