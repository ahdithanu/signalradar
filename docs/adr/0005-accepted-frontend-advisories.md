# 0005. Accept two moderate react-router 6 advisories for now

- Status: Resolved 2026-12-07: upgraded to React Router 7 (see Resolution)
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

## Resolution (2026-12-07)

The upgrade came early. On 2026-12-01 two new advisories covered every 6.x
release, with fixes only in 7.18.3 and later:

- GHSA-x8j4-g9rr-8j87 (high): polynomial-time ReDoS in `matchPath` and
  `matchRoutes` trailing-slash handling. Route matching runs on every
  navigation in this app, so unlike the SSR advisory above, this code path
  is used.
- GHSA-7m2v-44vx-v55w (moderate): open redirect through a tab character in
  `redirect()` paths.

The high one failed CI's `--audit-level=high` gate on PR #10, as designed.
`react-router-dom` moved from 6.30 to 7.18.7. Version 7 was the smallest
step: it keeps the component API this app uses (`BrowserRouter`, `Routes`,
`Route`, `Link`, `NavLink`, `Navigate`, `useNavigate`, `useLocation`), and
no route relies on the relative-path or `future`-flag behaviour that
changed. The lockfile otherwise only drops `@remix-run/router` and adds
`cookie` and `set-cookie-parser`.

Checked: `npm audit --omit=dev` reports 0 vulnerabilities, the moderate ones
above included. Type check, lint, the 39 frontend tests and the build pass.
In the browser, against a local API: the redirect to `/login`, the login to
sign-up link, the 404 page, and the header navigation between Dashboard,
Analytics and Settings, with the active link following the route.

One visible difference: v7 wraps navigation in React's `startTransition`, so
a page can render a moment after its URL changes. The tests and the flows
checked above don't depend on the old timing.
