# Signal Radar V2 — Phase 0: Audit, Target Architecture, Roadmap

| | |
|---|---|
| Status | **Approved 2026-11-29** with the recommended option for all nine decisions in §8. Phase 0.5 implemented: see [phase-0.5-report.md](phase-0.5-report.md). Amended 2026-12-07: eval plan tightened (§5.8, §5.9, Phase 3). |
| Date | 2026-11-29 |
| Audited code | `main` @ `3d71a41` plus 76 uncommitted working-tree changes (snapshot taken 08:46 UTC). A separate session is adding account notes in parallel; that work is not part of this snapshot. |
| Evidence | Every number in this document was measured on that snapshot unless marked *proposed*, *target* or *estimate*. Nothing here is a production metric. |

---

## 1. Summary

**What exists.** A working multi-tenant FastAPI + Postgres + React app, deployed on Render. It ingests events through a two-stage pipeline (raw events, then normalized signals), scores accounts with deterministic rules, and shows a ranked dashboard with evidence for each signal. Authentication via Supabase works, and tenant isolation has tests. There is no LLM usage, no agent code, no MCP server, no approval system and no CI.

**Biggest risks to V2, in order.**

1. **No safety net for change.** There is no CI. 76 changes are uncommitted, and the repo sits in iCloud-synced `~/Documents`, which has already damaged the git index once. Every later phase depends on fixing this.
2. **The data sources don't match the business.** Today's real sources are a public-company M&A feed and Crunchbase funding. Industrial distributors and local businesses are mostly private and absent from both. Choosing sources is the biggest open decision and the biggest risk to business value.
3. **Production shows fake or no data.** The production cron ingests *simulated* M&A data. Feed data lands in a system workspace that real users cannot see.
4. **Authorization is too thin for agents.** Roles (`owner`/`member`) are stored but never enforced. Tenant scoping is a hand-written `WHERE workspace_id = …` in each query. Agents and MCP tools multiply query paths, so this needs a structural guard before they exist.
5. **The UI shows a "probability" that isn't one.** `opportunityProbability` is `min(score / 100, 1)`, displayed as a percentage. The brief prohibits this, and it should go early.

**Recommended architecture.** Keep the stack and the monolith. Add the following:

- A Postgres-backed run engine: durable runs and steps, budgets, idempotency.
- A thin in-house LLM provider adapter.
- A deterministic workflow in which only *research* is a bounded tool-using agent loop. Qualification, opportunity and drafting are each one structured model call, validated in code.
- An evidence-first account intelligence model that separates verified facts, inferences and unknowns.
- A policy-driven approval state machine bound to a payload hash.
- An MCP server mounted in the same FastAPI app, calling the same service layer as REST.
- An in-repo evaluation suite with recorded model responses, so CI can run regressions at no API cost.

No new infrastructure beyond an optional background worker.

**Roadmap at a glance.** The phases keep your order, with four changes:

- A *Phase 0.5 Foundation* step comes first.
- The evaluation harness starts in Phase 2, alongside the first model call.
- Security controls land in the phase that creates each risk, not only in Phase 5.
- Business baseline measurement starts **now**.

| Phase | Theme | Size* | Depends on |
|---|---|---|---|
| 0.5 | Foundation: CI, dependency security, correctness fixes, logging, roles | M | — |
| 1 | Signal intelligence and evidence-first account intelligence (deterministic, no LLM) | L | 0.5 |
| 2 | Model layer, run engine, bounded workflows, eval harness skeleton | L | 1 |
| 3 | Evaluation datasets, calibration, regression gates, model comparison | M | 2, plus real outputs from a shadow run |
| 4 | Service layer, MCP (read-only first), approval state machine, mutating tools | L | 2 (4a), 3 (4b) |
| 5 | Dashboards, hardening, threat model v1, runbooks | M | 4 |
| 6 | UA Consulting deployment and measured outcomes | ongoing | 4, baseline data |
| 7 | Portfolio documentation and case study | S | 6 |

\*Relative size only; S < M < L. No calendar estimates.

**Decisions needed from you** are listed in §8. The first three gate Phase 0.5 and Phase 1.

---

## 2. What exists today

### 2.1 Stack and deployment

| Layer | Technology | Notes |
|---|---|---|
| Backend | Python 3.13, FastAPI 0.115.12, SQLAlchemy 2.0, Alembic, pydantic-settings | ~5,470 lines in `Backend/app` |
| Database | Postgres (Render `basic-256mb`; compose uses 16-alpine; tests ran on 17) | 8 tables, 2 migrations |
| Auth | Supabase Auth; backend verifies JWTs via JWKS (ES256/RS256/EdDSA) with a legacy HS256 fallback | `Backend/app/auth.py` |
| Frontend | React 18, Vite, TanStack Query, Tailwind, shadcn/ui | ~3,400 lines of app code and ~1,600 lines of tests outside `components/ui` (49 generated UI components, 39 unused) |
| Jobs | `python -m app.jobs.daily_feed` (Render cron, daily 06:00 UTC), `app.jobs.ingest` (manual) | |
| Deploy | `render.yaml`: free web service (API), free Docker web service (frontend served by `serve`), starter cron, Postgres | Migrations run inside the API **build** command |
| Local | `docker-compose.yml` (db, backend running migrations then uvicorn, frontend) | Docker was not available on this machine to re-verify |

### 2.2 Data model

| Table | Purpose | Notable constraints and indexes |
|---|---|---|
| `users` | Supabase user mirror | `email` unique |
| `workspaces`, `workspace_members` | Tenancy; role per member | `(user_id, workspace_id)` unique; `role` free text, never enforced |
| `accounts` | Company record plus static "intelligence" fields (`why_now`, `suggested_outreach_angle`, `recommended_buyer_persona`, `strategic_intelligence` JSON) | `(workspace_id, domain)` unique; indexes on name, domain, industry, ticker |
| `account_sources` | Per-account monitored source (e.g. website page) | `(account_id, source_type)` unique |
| `raw_events` | Fetched source data, the evidence | **`external_id` globally unique (cross-tenant bug)**; `content_hash` indexed; status lifecycle `pending → processed/skipped/error` |
| `signals` | Normalized product signal | FK to `raw_events` (nullable: seeded signals have no evidence) |
| `ingestion_runs` | Per-run counters and errors | Good template for agent run records |

Absent: notes (in progress in a parallel session), facts/inferences, stakeholders, ICP, qualifications, opportunities, actions, approvals, outcomes, audit log, LLM call records.

### 2.3 API

| Method and path | Auth | Purpose |
|---|---|---|
| `GET /health` | none | DB ping. **Returns 200 even when the DB is down** (body says `degraded`). |
| `GET /workspaces`, `POST /workspaces` | user | List and create workspaces |
| `GET /accounts/dashboard` | workspace | All accounts with signals and scores. **Unpaginated.** |
| `GET /accounts`, `GET /accounts/{id}` | workspace | Paginated list and detail. No UI uses them. |
| `PATCH /accounts/{id}` | workspace | Set status (added this month) |
| `GET /signals`, `GET /signals/{id}`, `GET /signals/{id}/evidence` | workspace | Signals and evidence chain. No UI uses them. |
| `GET /admin/ingestion-runs` | workspace (**any member**) | Ingestion observability |

### 2.4 Ingestion and scoring

- **Account-source pipeline** (`ingestion/runner.py`): extract per account source → `raw_events` (dedup by `external_id` and content hash) → normalizers (`positioning`, `funding`) → `signals`. Supports dry runs; one bad item no longer aborts a run.
- **Feed pipeline** (`ingestion/feed_runner.py`): global feed (FMP M&A, or a simulated version) → resolve or create an account (ticker → domain → normalized name; no fuzzy matching) → raw event → signal. Each item runs in its own savepoint.
- **Real extractors:** FMP M&A (needs a key; endpoint path unverified) and Crunchbase (needs a key). **Simulated:** website changes, FMP M&A, funding.
- **Scoring** (`services/scoring.py`): per signal, `type weight × recency bucket × freshness bonus`, summed per account. It is deterministic and tested. It is computed at read time, so it can't be sorted or filtered in SQL. Source credibility, frequency and user priority are not modelled.
- **Evidence API** computes a heuristic `confidenceScore` (0.5 plus bonuses). It is undocumented, not shown in the UI, and not calibrated.

### 2.5 Baseline quality gates (measured)

Backend gates were run twice: in a clean venv with the **exact pinned** `requirements.txt`, and in this machine's Anaconda environment, which has different versions (FastAPI 0.139, python-jose 3.3.0). Both pass.

| Gate | Result |
|---|---|
| `alembic upgrade head` from empty → `downgrade base` → `upgrade head` → `alembic check` | Clean; no model/migration drift |
| Backend `pytest` (pinned deps) | **58 passed**, 0 failed, 1 deprecation warning |
| Backend line coverage | **57%** (2,020 statements). 0%: all jobs, FMP/Crunchbase extractors, funding normalizer. Under 70%: auth (61%), feed runner (61%), account resolver (59%). |
| `pyflakes app` | 16 findings, all intentional model-registration imports marked `noqa` (`main.py`, `jobs/*`); no real defects |
| Frontend `vitest` | **31 passed** (4 files) |
| `tsc --noEmit` | Clean, **but `strict` is off** (`strictNullChecks: false`) |
| `eslint` | 0 errors, 9 warnings (fast-refresh hints in generated UI files) |
| `vite build` | OK. Main chunk 637 kB (188 kB gzip); Analytics 391 kB, loaded lazily |
| `pip-audit` (pinned) | **11 advisories in 5 packages:** starlette 0.46.2 ×7 (fixed in newer releases; needs a FastAPI upgrade), python-jose 3.5.0 ×1 (**no fix published**), ecdsa 0.19.2 ×1 (no fix; used by python-jose), python-dotenv ×1, pytest ×1 (dev only) |
| `npm audit --omit=dev` | **8 (6 high, 2 moderate):** react-router-dom (direct; open-redirect issues), zod (direct, **unused**), lodash, ws, dompurify, fflate and transitives; all except zod have non-breaking fixes |
| Secrets scan (pattern grep) | No committed keys or tokens found; `.env` is gitignored |
| Spearflow references | None found anywhere in the repo |

The commands to reproduce this baseline are in §10.

---

## 3. Findings

### 3.1 Reusable components (keep and build on)

| Component | Why it is worth keeping |
|---|---|
| Two-stage ingestion (`raw_events` → normalizer → `signals`) | Already the right shape for provenance: evidence is stored separately from interpretation. V2 extends it rather than replacing it. |
| Extractor and normalizer protocols, `SkipEvent`, dry-run semantics, per-item savepoints | Clean extension points; new sources plug in without touching runners |
| Deterministic scoring module plus tests | Matches "explainable, deterministic"; extend it, don't rewrite it |
| Auth (JWKS with cache, rotation, outage handling, 503 on cold outage) plus 14 JWT tests | Solid; the library underneath should change (§3.3 S2) |
| `WorkspaceContext` dependency and tenant-isolation tests | The pattern to generalize into a scoped service layer |
| `ingestion_runs` | Template for `agent_runs` |
| Evidence endpoint | Basis for the evidence-inspection UI |
| Frontend: central API client, React Query, workspace state machine, optimistic mutations with rollback, fake-API page tests | Good foundation for the operations UI |
| Savepoint test fixture (`join_transaction_mode="create_savepoint"`) | Lets tests exercise real commits safely |

### 3.2 Technical debt

| Item | Impact | When to address |
|---|---|---|
| No CI | Regressions are caught only by hand | 0.5 |
| 76 uncommitted changes; repo in iCloud `~/Documents` (evicted `node_modules`, previously corrupted `.git/index`) | Risk of losing work; tools hang in place | 0.5 (your action) |
| Python deps not locked (pins only; this machine runs different versions) | Builds aren't reproducible | 0.5 |
| TypeScript `strict` off | The null crashes fixed this month went undetected | 0.5 (enable incrementally) |
| `accounts` stores "intelligence" as free-text and JSON columns with no provenance | Can't tell fact from guess | 1 |
| M&A events stored and scored as `funding`; positioning ingest always simulated; simulated extractors with hard-coded dates | Misleading signals | 1 |
| Jobs and real extractors at 0% coverage | The production cron path is untested | 0.5 / 1 |
| Stale docs (`docs/frontend_audit.md` says fully mocked; `backend_architecture.md` documents non-existent watchlists) | Misleads future work | 0.5 (mark historical) |
| 39 unused UI components, unused deps (`zod`, `@hookform/resolvers`, `fast-png`, …), Bun lockfiles alongside npm | Noise; zod is a live advisory | 0.5 |
| Score computed per request in Python over all signals | Can't rank or filter in SQL | 1 |

### 3.3 Security findings

Severity is my judgment for the *V2* threat model, where agents and external content raise the stakes.

| # | Finding | Severity | Evidence | Fix in |
|---|---|---|---|---|
| S1 | Known-vulnerable dependencies: Starlette (7 advisories, including request-handling DoS), react-router (open redirect) | High | §2.5 | 0.5. FastAPI 0.139 already passes all 58 tests on this machine, so the upgrade is low risk. |
| S2 | `python-jose` has an unfixed key-confusion advisory and pulls in `ecdsa` (unfixed timing issue) | Medium | pip-audit | 0.5: migrate to PyJWT. Our HS256 path uses only the configured secret, so I *believe* it isn't exploitable, but I have not proven that with an attack test. |
| S3 | Roles stored but never enforced: any member can change any account and read admin data | Medium (High once agents can act) | `routes/*` have no role checks | 0.5 (role helper), 4 (policy engine) |
| S4 | Tenant scoping is hand-written per query; nothing structural stops a missed filter | Medium (High with MCP) | `routes/*.py`, 7 isolation tests | 1–2 (scoped repository layer), 4 (MCP isolation tests), 5 (evaluate Postgres RLS) |
| S5 | `raw_events.external_id` globally unique: one tenant's ingestion silently blocks another's | Medium | schema | 0.5 (migration to `(workspace_id, source, external_id)`) |
| S6 | No rate limits or body-size limits on any endpoint | Medium (cost risk once LLMs exist) | `main.py` | 0.5 (basic), 4 (per-token limits for MCP) |
| S7 | Auth bypass (`AUTH_ENABLED=false`) is the **default**, guarded only by `APP_ENV=production` | Medium | `config.py` | 0.5: fail closed; default to auth on |
| S8 | External content (`raw_payload`) is stored and served verbatim | Low today, **High once fed to a model** (prompt injection) | evidence API | 1 (store as data, size caps), 2 (untrusted-content handling, tool allowlists enforced in code) |
| S9 | No audit trail of user or system actions (stdout logs only) | Medium | — | 0.5 (structured logs), 4 (append-only action log) |
| S10 | JWT issuer not validated (audience is) | Low (keys are project-specific) | `auth.py` | 0.5 |
| S11 | Containers run as root with build tools installed | Low | Dockerfiles | 5 |
| S12 | `/health` returns 200 with the DB down, masking outages from Render health checks | Low (reliability) | `health.py` | 0.5 |

### 3.4 Scalability constraints

- `GET /accounts/dashboard` loads every account and every signal, then scores in Python on every request. That's fine at hundreds of accounts and wrong at tens of thousands. *Fix:* store a score per account in a snapshot table and paginate.
- Entity resolution matches names by loading every account whose name contains the first 3 characters. *Fix:* a stored `normalized_name` column with an index.
- The free Render web service sleeps when idle, so the first request is slow. Long-running agent work cannot live inside request handlers. **V2 needs a place to run background work** (decision D5).
- Migrations run in the build step: if the deploy then fails, the database is ahead of the running code. Prefer a separate pre-deploy step and backward-compatible migrations.
- Single API instance: in-memory caches and rate limits are per process. That's acceptable at this scale and should be documented.

### 3.5 Correctness issues that affect real use

1. The production cron runs `daily_feed` **without `--real`**, so it ingests simulated M&A data daily. Simulated dates shift each run, so duplicate signals appear about every 8 days.
2. Feed data goes to system workspace `cccccccc-…`, whose only member is the dev user. Real users get an empty auto-created workspace.
3. "Prob." in the table, top cards and drawer is `score / 100` rendered as a percentage. It isn't a probability.
4. Notes: being fixed in the parallel session.

---

## 4. Capability map: target vs. today

| Target capability | Today | Gap |
|---|---|---|
| **1. Signal engine:** news, hiring, funding, tech adoption, expansion, industry triggers, user sources | Funding (Crunchbase), M&A (FMP), website change (simulated) | Real sources for the ICP; taxonomy; user-configured sources |
| Normalization, dedup, entity resolution | Yes (exact dedup, strict resolution) | Cross-source clustering, per-tenant dedup, ambiguity handling and a review queue |
| Source attribution, evidence, provenance | Partial (`raw_events` linked to signals; seeded signals have none) | Provenance fields, quote spans, retention policy |
| Freshness and confidence scoring | Freshness yes; confidence is an undocumented heuristic | Documented, rules-based evidence strength; source credibility; corroboration |
| **2. Account intelligence:** profiles, stakeholders, history, context, tech stack, qualification, prior actions, hypotheses, evidence | Static columns on `accounts` | All of it, with fact / inference / unknown separation |
| Context retrieval | — | Deterministic, task-scoped selection with token budget |
| **3. Orchestration:** structured outputs, tools, persistent state, budgets, timeouts, retries, idempotency, recovery, termination | — | All |
| **4. MCP server** with authz, isolation, validation, rate limits, audit | — | All |
| **5. Evaluation framework** | Unit tests for scoring and ingestion only | All |
| **6. Approvals:** state machine, payload binding, immutable audit | Status changes only | All |
| **7. Observability:** traces, costs, tokens, latency, errors, dashboards, redaction | `ingestion_runs`, plain logs, partial log scrubbing (FMP key) | Nearly all |
| **8. Operations UI:** intelligence workspace, feed, queue, evidence, runs, approvals, evals, cost, outcomes | Feed, ranked table, drawer, analytics charts | Evidence view, runs, approvals, evals, cost, outcomes; probability removal |
| **9. Model layer:** multi-provider, routing, evaluated fallbacks | — | All |
| **10. Security:** injection, tool authz, tenant leakage, credentials, PII, resource limits, duplicate actions | JWT auth, tenant tests | Most controls |

---

## 5. Proposed architecture

### 5.1 Principles

1. **Code enforces policy, models don't.** Authorization, tenant scope, tool allowlists, budgets and approval requirements are checked in Python before and after every model call. Prompts are never the control.
2. **Evidence before inference.** Every inference or recommendation cites evidence IDs that exist in the caller's workspace, and quotes must match stored text. Ungrounded output is rejected, not shown with a warning.
3. **The least autonomous design that works.** Use a deterministic workflow by default, a single structured model call when judgment is needed, and an agent loop only where the next step genuinely depends on what was just found.
4. **One service layer.** REST, MCP, jobs and agents call the same workspace-scoped services. There is no second path to the data.
5. **No new infrastructure without a measured need.** Postgres holds state, queue, traces and eval results until a measurement says otherwise.

### 5.2 Components

```mermaid
flowchart LR
  subgraph Sources[External sources: untrusted]
    W[Company sites and careers pages]
    N[News]
    J[Job postings]
    F[Funding and M&A feeds]
    U[CSV and manual import]
  end
  Sources --> X[Extractors<br/>robots, rate limits, size caps]
  X --> E[(raw_events = evidence<br/>provenance, hash)]
  E --> NZ[Normalizers + classifiers<br/>rules first, LLM later]
  NZ --> S[(signals)]
  NZ --> R[Entity resolution<br/>deterministic + review queue]
  R --> A[(accounts)]
  S & A --> AI[(Account intelligence<br/>facts / inferences / unknowns)]
  AI --> CTX[Context retrieval<br/>task-scoped, token-budgeted]
  CTX --> WF[Run engine<br/>durable runs and steps, budgets, idempotency]
  WF --> LLM[Model adapter<br/>Anthropic / OpenAI / Fireworks]
  WF --> P[(proposed_actions<br/>+ append-only action_events)]
  P --> AP[Approval state machine + policy]
  AP --> EXE[Executors<br/>v1: human sends; later drafts or CRM]
  SVC[Workspace-scoped service layer] --- AI & P & S
  REST[REST API] --> SVC
  MCP[MCP server /mcp<br/>tokens, scopes, rate limits, audit] --> SVC
  UI[React operations UI] --> REST
  WF --> OBS[(runs, steps, model_calls, tool_calls)]
  EV[Eval suite<br/>datasets + recorded responses] --> WF
```

### 5.3 Data model additions (proposed)

| Table | Key columns | Phase |
|---|---|---|
| `sources` | `workspace_id`, kind, config JSON, credibility tier, terms-of-use note, enabled, schedule | 1 |
| `raw_events` (extend) | `source_id`, `retrieved_via`, `retrieved_at`, `content_hash`, size-capped `content_excerpt`; unique `(workspace_id, source_id, external_id)` | 0.5 / 1 |
| `signals` (extend) | `extraction_method` (`rule:<name>` or `llm:<model>@<prompt_version>`), `evidence_strength` plus documented rule, `cluster_id` for corroboration | 1 |
| `signal_evidence` | `signal_id`, `raw_event_id`, quote, offsets | 1 |
| `account_facts` | `account_id`, field, value JSON, **`kind`: verified / inferred**, `evidence_ids`, `asserted_by` (rule, run, user), `observed_at`, `superseded_by` | 1 |
| `icp_profiles` | Workspace, version, criteria (field, operator, weight, required) | 1 |
| `stakeholders` (gated by decision D7) | Name, role, source evidence, `pii` flag, retention | 1 or 4 |
| `account_score_snapshots` | Account, score, breakdown JSON, `computed_at` | 1 |
| `agent_runs`, `agent_steps` | Kind, status, budgets, consumed, `idempotency_key` (unique), `trace_id`, error category, attempt | 2 |
| `model_calls`, `tool_calls` | Provider, model, prompt version and hash, tokens in/out, cost estimate, latency, outcome | 2 |
| `qualifications` | Account, ICP version, run, per-criterion `{met, not_met, unknown}` plus evidence IDs | 2 |
| `opportunities` | Hypothesis, evidence IDs, status | 2 |
| `proposed_actions` | Kind, payload JSON, **`payload_sha256`**, policy decision, status, `expires_at`, `idempotency_key` | 4 |
| `action_events` | **Append-only** (UPDATE/DELETE revoked or blocked by trigger): actor, from → to state, payload hash | 4 |
| `api_tokens` | Workspace, hashed secret, scopes, `expires_at`, `revoked_at` | 4 |
| `eval_runs`, `eval_results` | Suite, dataset version, model, prompt version, git SHA, metrics | 2–3 |
| `outcomes` | Account or action, type (reply, meeting, opportunity, won), value, source (manual or CRM), recorded by | 4–6 |

"Unknown" is not stored. It is computed: an ICP criterion with no supporting fact is unknown, so it can't go stale.

### 5.4 Which responsibilities need an agent?

| Responsibility | Design | Why |
|---|---|---|
| Signal discovery and normalization | **Deterministic** extractors plus rule classifiers. In Phase 2, one structured LLM call classifies unstructured text (news, job posts) into the taxonomy and must quote its supporting span. | Volume is high and repeatable; rules are cheaper, testable and auditable |
| Entity resolution | **Deterministic** (canonical domain, normalized name plus location). Ambiguous matches go to a human review queue and are never auto-merged. | Wrong merges corrupt everything downstream; precision matters more than recall |
| Research | **Bounded agent loop**: allowlisted tools only (`fetch_page` on allowlisted domains with robots.txt honored, `search_signals`, `get_account_context`, `record_inference`). Hard limits on steps, tokens, wall-clock and cost. | The only step where the next action depends on what was just found |
| Qualification | **Rules plus one structured call.** Hard criteria (industry, size, region) are checked in code; judgment criteria get one call returning `met / not_met / unknown` with evidence IDs. | Explainable and evaluable per criterion |
| Opportunity | **One structured call** with citation validation | A synthesis step; a loop adds cost without adding evidence |
| Action / outreach draft | **One structured call** producing a draft and a `proposed_action`. **Never executes.** | Execution is a policy decision, not a model decision |

That is one agent loop and three single calls inside one deterministic workflow, not four agents.

### 5.5 Run engine

- **State:** `agent_runs` (queued → running → succeeded / failed / budget_exceeded / cancelled) and `agent_steps` (each model or tool call persisted *before* and *after* execution).
- **Work claiming:** `SELECT … FOR UPDATE SKIP LOCKED` on queued runs. This is Postgres only; `CLAUDE.md` rules out separate queue systems, and this keeps that rule.
- **Idempotency:** the caller supplies `idempotency_key` (unique). Steps are keyed `(run_id, step_no)`, and a resumed run replays completed steps from storage instead of re-calling models or tools.
- **Budgets:** max steps, tokens, estimated cost and wall-clock per run, plus a daily cost cap per workspace, all checked in code before every call.
- **Retries:** only for transient categories (timeout, 429, 5xx), with exponential backoff and jitter and a capped attempt count. Validation failures get one repair attempt, then the step fails.
- **Termination:** success schema satisfied, budget exhausted, policy violation, or no progress for N steps.

### 5.6 Approvals

```
proposed ──policy: auto-allowed──▶ approved
   │
   └─policy: needs approval─▶ pending_approval ─┬─approve─▶ approved ─execute─▶ executing ─┬─▶ executed
                                                ├─reject──▶ rejected                        └─▶ failed
                                                ├─cancel──▶ cancelled
                                                └─timeout─▶ expired
```

- An approval records `payload_sha256`. The executor recomputes the hash and **refuses on mismatch**. Editing a draft creates a new proposal that needs its own approval.
- Policy is code plus a per-workspace config: these actions always require approval — external communication, CRM writes, paid operations, exports of sensitive data, and anything irreversible. Roles decide who may approve.
- **v1 executor sends nothing.** "Execute" hands the approved draft to the human and records that it was sent. Gmail drafts or CRM writes come later behind the same interface (decision D6).

### 5.7 MCP server

- The official Python MCP SDK over Streamable HTTP, mounted at `/mcp` in the existing FastAPI app, calling the same service layer as REST.
- **Auth v1:** workspace-scoped API tokens (hashed at rest, scopes `read` / `propose`, expiring, revocable from the UI). OAuth is needed for some hosted clients and comes later (decision D8).
- **Tools:** read tools in 4a (`search_accounts`, `get_account_context`, `list_recent_signals`, `get_signal_evidence`, `get_opportunity`, `get_execution_status`); compute and propose tools in 4b (`qualify_account`, `recommend_next_action`, `create_outreach_draft`, `submit_action_for_approval`). **No MCP tool executes an external action.** Execution exists only behind human approval in the UI.
- Pydantic models generate strict input/output JSON Schemas. Per-token rate limits apply. Every call writes an audit row with token, tool, arguments hash, outcome and latency.

### 5.8 Model layer

- A thin internal interface: `generate(task, messages, tools?, output_schema?) → {parsed, usage, cost_estimate, latency, provider, model, prompt_version}`. Provider adapters use the official SDKs. Business logic never imports a provider SDK. `model` is the model the response reports, which can differ from the one requested (see §5.9).
- **Routing:** a versioned config maps each task to a primary model and an optional fallback. **A fallback is allowed only if its eval results for that task are recorded.**
- **Candidates:** Claude (`claude-haiku-5-5`, `claude-sonnet-5-5`, `claude-opus-5-5`, `claude-fable-5-2`) and the current OpenAI and Fireworks-hosted models at evaluation time, chosen per task by Phase 3 results. **No prices are assumed in this document.** A pricing table with source URL and date is entered by hand when Phase 2 starts, and every cost figure is labeled an estimate.
- **Prompts:** versioned files, with content hash recorded on every call.

### 5.9 Evaluation framework

- **Datasets** live in-repo (`evals/datasets/<suite>/v<N>.jsonl`) with a schema and a short datasheet: source, labeler, date, known biases.
- **Suites:** signal classification, entity resolution, grounding (unsupported claims), qualification (precision and recall per criterion), tool selection and argument validity, task completion, policy compliance (including prompt-injection fixtures), latency and cost.
- **Deterministic assertions first.** Model-graded scoring only for subjective quality (outreach relevance and tone), calibrated against your hand labels with agreement reported.
- **Sized to the decision.** Before data is collected, each task's comparison states the smallest difference worth acting on. The 95% interval on a pass rate is roughly ±1/√n: 30 accounts gives about ±18 points, 100 about ±10. Here n counts distinct accounts. Repeat runs on the same account tend to agree, so they narrow the interval far less than new accounts do. When the data can't resolve a difference, the cheaper model is chosen and the report says "no measured difference".
- **Held-out test set.** Each dataset is split once, at random, stratified by task or industry, never by baseline score. Prompt tuning sees only the training split. The held-out score is the one reported.
- **Both directions.** Qualification cases include accounts that should fail a criterion and accounts that should come back `unknown`. Research cases include ones where the agent should not fetch. Results are reported as precision, recall and false-positive rate, not a single pass rate, so "always qualify" or "always fetch" can't score well.
- **Grade the output that matters.** The research agent is graded on what it recorded (`record_inference` rows and their evidence IDs), not on its transcript. Outreach drafts are judged pairwise against frozen baseline drafts, with the A/B order randomized per case and a structured-output judge that is never the model under test.
- **Plumbing failures kept out of the score.** Timeouts, API errors after retries and served-model mismatches go to an errors log with a failure class, not into the results. A response cut off at `max_tokens` is kept and marked truncated, but not averaged in as wrong. Refusals are their own metric.
- **The model that answered is recorded and checked.** Every result row stores the model the response reports, compared by exact match: `claude-opus-5-5` starts with `claude-opus-5`, so a prefix check would accept the wrong model. A mismatch is logged as an error and fails the run. With server-side fallbacks on, Claude can answer a refused request with another model and keep using it for later turns. So per-model comparisons run with server-side and app-level fallbacks off, and one separate run uses the production routing.
- **The eval is tested before it's trusted.** Before the first paid run, a known-correct answer and an empty answer go through the runner and grader. They must score about 100% and 0%.
- **Output layout.** One `results.jsonl` row per case and run, plus one trace file per case and run. That is the layout the Claude API eval guides use, so their report builder can render it for internal review. It does not replace the eval dashboard in Phase 5.
- **CI regression without API spend:** recorded model responses are replayed, so a prompt, model or tool change without re-recording fails CI. Live runs happen on demand or nightly under a spend cap. Results are stored by model, prompt version and git SHA.
- Real UA Consulting data is needed for credible datasets, so Phase 3 follows a short *shadow run* at the end of Phase 2. Labels must be reviewed by a human (you). I won't fabricate them. Sizing to the decision means the labeling volume is real: about 100 distinct accounts per task for ±10 points, including the accounts you label "should fail" or `unknown`.

### 5.10 Observability

- **Phase 0.5:** JSON logs, `X-Request-Id` middleware, a redaction filter (tokens, keys, emails, payload bodies) with tests.
- **Phase 2:** run, step, model-call and tool-call tables *are* the trace store (trace ID per run). They feed the cost and reliability dashboards directly.
- **Phase 5:** dashboards in the app; optional OpenTelemetry export if an external backend is chosen. No collector is run on the free tier.

### 5.11 Key decisions (to become ADRs once approved)

| Decision | Options considered | Proposed choice and tradeoff |
|---|---|---|
| Durable execution | Celery + Redis; Temporal; Postgres job table | **Postgres.** No new infra and transactional with the data. Costs some throughput, which is irrelevant at this scale. Revisit if runs exceed a few per second. |
| Agent framework | LangChain/LangGraph; LlamaIndex; LiteLLM; thin in-house adapter | **Thin adapter plus official SDKs.** Full control of tracing, budgets and schemas, and no hidden prompts. Costs a few hundred lines to own. |
| Retrieval | Vector DB; pgvector; structured SQL selection | **Structured SQL selection first.** Data is mostly structured and per account. Add pgvector only if evals show retrieval misses on unstructured text. |
| Tenant enforcement | Per-query filters (today); scoped repository; Postgres RLS | **Scoped repository now, plus isolation tests for every service function.** Evaluate RLS in Phase 5 as defense in depth; it complicates sessions and migrations. |
| Public signal storage | Per-workspace copies; shared global corpus | **Per-workspace for now** (decision D4). Simplest and isolated, at the cost of duplicate fetching. Revisit when a second tenant exists. |
| MCP auth | OAuth 2.1 now; API tokens now and OAuth later | **Tokens first.** Fast and auditable; some hosted clients can't connect until OAuth lands. |
| JWT library | Keep python-jose; PyJWT | **PyJWT.** Maintained, with built-in JWKS client; a small migration covered by the existing 14 tests. |
| Trace store | OTel backend; Postgres tables | **Postgres tables.** Free, queryable and joinable to business data. No flame graphs; OTel export is optional later. |

---

## 6. Roadmap

Each phase ends with the report your brief specifies: scope, files, decisions (ADRs), test results, eval results, limitations, security notes, acceptance criteria, next steps. Thresholds marked *target* are proposals for you to confirm, not results.

### Phase 0.5: Foundation (M)

Scope:
- **Your action:** move the repo out of iCloud `~/Documents` (for example to `~/Code/SignalRadar`).
- Commit the current audit, status and notes work on a branch and merge it through a PR.
- **CI** (GitHub Actions): backend job with a Postgres service, pinned or locked deps, `alembic upgrade → downgrade → upgrade → check`, pytest with a coverage floor at the current 57%, ratcheting up. Frontend job: `npm ci`, tsc, eslint, vitest, build. Plus `pip-audit` and `npm audit --omit=dev`.
- **Dependencies:** upgrade FastAPI/Starlette; replace python-jose with PyJWT; bump python-dotenv and pytest; `npm audit fix`; remove unused deps (zod first) and Bun lockfiles. Add a Python lock file and pin the Node version to match the Dockerfile.
- **Correctness:**
  - `raw_events` uniqueness per workspace (migration plus cross-tenant test).
  - `/health` returns 503 when the DB is down.
  - Replace "Prob." with the score plus a "why" breakdown.
  - Rename or remove `confidenceScore`.
  - Cron data mode and feed visibility per decisions D2 and D4.
- **Security:** auth on by default (fail closed); JWT issuer check; role helper with admin endpoints owner-only; basic rate and body-size limits.
- **Observability:** JSON logs, request IDs, redaction filter with tests.
- **Docs:** `docs/adr/` with template; mark stale docs historical.

Acceptance:
- CI is required on `main` and green.
- Zero high-severity advisories in production deps, or each one documented with a reason.
- Tests prove the per-workspace dedup fix, 503 health and owner-only admin.
- No request or log line contains a token (redaction test).
- The UI shows no probability.

### Phase 1: Signal intelligence and account intelligence (L, deterministic, no LLM)

Scope:
- `sources` registry with credibility tier and terms note.
- Real extractors chosen in D3. A realistic first set: CSV/manual account import, website and careers-page monitoring of those accounts (robots.txt, rate limits, size caps, allowlist), one news source, one job-posting source.
- Taxonomy covering hiring, funding, expansion, tech adoption, leadership change, announcement, plus configurable industry triggers.
- Cross-source clustering for corroboration.
- Entity resolution with `normalized_name` and a review queue.
- Scoring v2: type × recency × source credibility × corroboration × user priority, with a returned breakdown and stored snapshots.
- `account_facts`, `icp_profiles`, context retrieval service.
- Scoped repository layer.
- UI: evidence inspection, account intelligence view (facts / inferences / unknowns).
- Paginated dashboard.
- Threat model v0 for ingestion.

Acceptance:
- 100% of new signals link to at least one evidence row with URL, retrieval time and hash.
- Re-ingesting the same item creates nothing.
- Resolution precision ≥ 0.95 on a hand-labeled set of ≥ 50 pairs (*target*).
- Every service function has a cross-tenant test.
- Context retrieval stays within its token budget on the largest seeded account.
- Score breakdown sums to the score.

### Phase 2: Model layer, run engine, bounded workflows (L)

Scope:
- Provider adapter (Anthropic first, then OpenAI and Fireworks).
- Prompt registry, run engine (§5.5), the four workflow steps (§5.4).
- Grounding validator.
- Untrusted-content handling: external text is wrapped and labeled as data; tools are allowlisted in code; tool arguments are validated.
- Eval harness skeleton with grounding and qualification suites; recorded-response replay.
- Worker per decision D5.
- Shadow run on a small real UA Consulting account list, reviewed by you.

Acceptance (all automated tests):
- A killed worker resumes or fails cleanly without duplicate side effects.
- Budget overrun terminates with a reason.
- An ungrounded claim is rejected.
- Injection fixtures cause no out-of-allowlist tool call.
- Every model call records tokens, estimated cost, latency and prompt version.

### Phase 3: Evaluation datasets and regression (M)

Scope:
- Versioned datasets from shadow-run data plus adversarial cases (injection, conflicting evidence, stale data, lookalike companies, cross-tenant bait), with your labels.
- Negative cases: accounts that should fail qualification or come back `unknown`, and research cases where the agent should not fetch.
- A fixed train/held-out split per dataset.
- All §5.9 metrics.
- Judge calibration.
- CI regression gate.
- Per-task model comparison across providers, which feeds routing.

Acceptance:
- `make eval` reproduces stored results exactly from recordings.
- An unrecorded prompt change fails CI.
- A comparison report per task with sample sizes and intervals.
- Each report states the smallest difference worth acting on, and either shows the data can detect it or says it can't.
- Headline scores come from the held-out split.
- Errors, truncations and refusals are reported separately from wrong answers.
- Every result row records the model that answered; any mismatch is logged as an error and fails the run.
- Before the first paid run, a known-correct answer scores about 100% and an empty answer about 0%.
- Judge agreement with human labels reported before any judge metric is used.

### Phase 4: Service layer, MCP and approvals (L)

**4a** (can start after Phase 2):
- API tokens.
- Read-only MCP tools.
- Audit log and per-token rate limits.

**4b:**
- Approval state machine (§5.6) and policy engine.
- Append-only `action_events`.
- Propose-scoped MCP tools.
- Approval queue UI with payload diff.
- Expiry job.
- Outcome recording.

Acceptance (all automated tests):
- A modified approved payload is refused.
- The same idempotency key produces a single execution.
- An expired approval can't execute.
- A workspace A token can't read workspace B.
- A read-scoped token can't propose.
- `action_events` rejects UPDATE and DELETE at the DB level.
- Every MCP call is audited.

### Phase 5: Observability, reliability, hardening (M)

Scope:
- Reliability, cost, eval and approval dashboards.
- Error-rate alerting.
- Threat model v1 (STRIDE per component).
- PII inventory and retention.
- Secret scanning in CI.
- RLS evaluation.
- Container hardening.
- Backup restore drill: Render backup coverage on the current plan is **not verified**.
- Load test of list endpoints.
- Runbooks.

Acceptance:
- Every runbook is exercised once.
- A restore is tested.
- Dashboards match raw table queries.

### Phase 6: UA Consulting deployment and measurement (ongoing)

Scope:
- ICPs for industrial distributors and local businesses.
- Real sources on schedule.
- A review cadence for you.
- Outcome tracking.
- Comparison against the manual baseline (§7).

Acceptance: a defined operating period, with each metric reported as *measured*, *estimated* or *simulated*.

### Phase 7: Portfolio (S)

Architecture doc, ADRs, threat model, eval report, model and cost comparison, case study, demo script. Business-confidential data and personal data are scrubbed before anything is published.

---

## 7. Business measurement: start the baseline now

Improvement claims need a manual baseline captured *before* the system changes how you work. **Starting this week**, for each account you research by hand, log in a simple sheet:

- date and account
- minutes spent researching
- sources used
- qualified (yes or no) and why
- outreach sent (yes or no)
- reply (yes or no, and date)
- meeting booked
- opportunity value, if any

From Phase 2 the system logs the same fields automatically. Even 20–30 baseline accounts give a usable comparison (*estimate*). More is better.

---

## 8. Decisions needed from you

**Accepted 2026-11-29:** every decision below with the recommended option. D2, D4 and the Phase 0.5 scope are recorded as ADRs in [`docs/adr/`](../adr/README.md).

| # | Decision | My recommendation |
|---|---|---|
| D1 | Approve Phase 0.5 before Phase 1 | **Yes** |
| D2 | Production cron: switch to real FMP data, or pause it until Phase 1 sources exist | **Pause it.** M&A among public companies doesn't fit the UA ICP; stop writing fake data to production now. |
| D3 | Initial data sources for the UA ICP; each needs a terms-of-use check for automated access and storage | **Start narrow:** your target lists (CSV) plus website and careers monitoring of those accounts plus one news source. Defer broad discovery. |
| D4 | Public signals: per-workspace copies or a shared corpus | **Per-workspace** until a second tenant exists |
| D5 | Background execution: scheduled batches on the existing cron, or an always-on paid worker | **Scheduled batches** through Phase 3; a worker when on-demand runs matter |
| D6 | Execution scope v1, and which CRM, if any | **Human sends; the system records it.** Gmail drafts next. CRM once named. |
| D7 | Stakeholder data | **Defer until Phase 4.** Then only business contact info published on company sites, with retention rules. |
| D8 | MCP auth v1 | **Workspace API tokens**; OAuth later |
| D9 | Model providers and a monthly spend cap; which API keys you will fund | Anthropic key required for Phase 2. OpenAI and Fireworks keys needed only for the Phase 3 comparison. **Set a hard monthly cap** that the code enforces. |

---

## 9. Known limitations of this audit

- The UI was exercised against a local API in dev-auth mode, not against real Supabase or the deployed Render services. Production configuration and data were not inspected.
- Docker images and `docker compose up` were not run (no Docker daemon on this machine).
- The FMP endpoint path and Crunchbase access were not verified against the live APIs.
- Security findings come from code review and dependency scanning, not penetration testing. S2's exploitability was not tested.
- Frontend test coverage was not measured. Backend coverage is line coverage only.

## 10. Reproducing the baseline

Run from a copy outside iCloud, with a throwaway Postgres:

```bash
cd Backend && python -m venv .venv && .venv/bin/pip install -r requirements.txt pytest-cov pip-audit
DATABASE_URL=postgresql://signal_user@127.0.0.1:54329/signal_radar .venv/bin/alembic upgrade head
DATABASE_URL=postgresql://signal_user@127.0.0.1:54329/signal_radar .venv/bin/alembic downgrade base && DATABASE_URL=postgresql://signal_user@127.0.0.1:54329/signal_radar .venv/bin/alembic upgrade head && DATABASE_URL=postgresql://signal_user@127.0.0.1:54329/signal_radar .venv/bin/alembic check
DATABASE_URL=postgresql://signal_user@127.0.0.1:54329/signal_radar .venv/bin/pytest -q --cov=app
.venv/bin/pip-audit -r requirements.txt
cd ../Frontend && npm ci --legacy-peer-deps && npx vitest run && npx tsc --noEmit -p tsconfig.app.json && npx eslint . && npx vite build && npm audit --omit=dev
```
