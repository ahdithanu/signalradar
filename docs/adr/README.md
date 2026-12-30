# Architecture decision records

One file per decision that changes how the system is built or run. Each
record states the problem, the options considered, the choice and its
consequences, so a later reader can tell whether the reasoning still holds.

| # | Decision | Status | Date |
|---|---|---|---|
| [0001](0001-pyjwt-for-token-verification.md) | Verify Supabase tokens with PyJWT; require issuer | Accepted | 2026-11-29 |
| [0002](0002-python-dependency-locking.md) | Hash-locked Python dependencies with pip-tools | Accepted | 2026-11-29 |
| [0003](0003-fail-closed-auth-and-roles.md) | Authentication fails closed; owner role enforced | Accepted | 2026-11-29 |
| [0004](0004-request-limits.md) | In-process per-user rate limits and a body-size cap | Accepted | 2026-11-29 |
| [0005](0005-accepted-frontend-advisories.md) | Accept two moderate react-router 6 advisories for now | Resolved 2026-12-07 (React Router 7) | 2026-11-29 |
| [0006](0006-pause-simulated-feed.md) | No simulated data in production; feed cron becomes a keepalive | Accepted | 2026-11-29 |
| [0007](0007-per-workspace-evidence.md) | Evidence is stored and deduplicated per workspace | Accepted | 2026-11-29 |
| [0008](0008-structured-logging.md) | JSON logs with request IDs and redaction, stored nowhere else | Accepted | 2026-11-29 |
| [0009](0009-retire-crunchbase-extractor.md) | Retire the Crunchbase extractor; keep the funding normalizer | Accepted | 2026-12-29 |

The V2 roadmap and the decisions taken at Phase 0 (D1–D9) are in
[`docs/v2/phase-0-audit-and-roadmap.md`](../v2/phase-0-audit-and-roadmap.md).

## Template

```markdown
# NNNN. Title

- Status: Proposed | Accepted | Superseded by NNNN
- Date: YYYY-MM-DD

## Context
What problem forces a decision, with evidence.

## Options considered
1. ...
2. ...

## Decision
What we chose and why it beats the alternatives here.

## Consequences
What gets easier, what gets harder, what to revisit and when.
```
