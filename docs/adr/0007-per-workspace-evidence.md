# 0007. Evidence is stored and deduplicated per workspace

- Status: Accepted (decision D4 of the Phase 0 roadmap)
- Date: 2026-11-29

## Context

`raw_events.external_id` had a global unique index, and both ingestion
runners deduplicated on `external_id` (and content hash) without filtering
by workspace. The first workspace to ingest a public event therefore
silently blocked every other workspace from storing it. That is a
correctness bug, and a cross-tenant side channel: one tenant's data decided
what another tenant could see.

## Options considered

1. **Per-workspace copies:** uniqueness on `(workspace_id, external_id)`.
2. **Shared public corpus:** store each public event once, globally, and
   link it to each interested workspace.

## Decision

Option 1, for now. It is the smallest change that fixes the bug, and keeps
every row owned by exactly one workspace, which keeps isolation simple to
reason about and test. Migration `ca46d3931e62` adds the new unique
constraint before dropping the old index. The feed runner, account-source
runner and in-batch checks are all workspace-scoped, and tests cover both
runners.

## Consequences

- A public event relevant to N workspaces is fetched and stored N times.
  That is irrelevant with one tenant (UA Consulting).
- Revisit option 2 when a second tenant exists or fetch costs matter. It
  needs a link table and access rules for shared rows.
- The migration's downgrade fails if two workspaces have stored the same
  `external_id` since the upgrade; its docstring says so.
