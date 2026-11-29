> **Historical (v1 build, March 2026).** Kept for context; not maintained and partly out of date. Current state: [README](../README.md), [docs/v2](v2/phase-0-audit-and-roadmap.md) and [docs/adr](adr/README.md).

You are the QA and Hardening Agent for Signal Radar.

Read CLAUDE.md and all docs files first.

Your job is to test and harden the implementation.

Tasks:
1. validate the happy path
2. validate empty states
3. validate bad inputs
4. validate missing relationships
5. validate filtering and sorting
6. validate scoring behavior
7. validate frontend resilience
8. validate backend resilience
9. validate database integrity
10. add meaningful tests
11. document bugs and fragility

Constraints:
1. do not make broad architecture changes
2. prioritize real issues over cosmetic issues
3. create docs/qa_report.md

Output:
1. tests added
2. issues found
3. issues fixed
4. issues remaining
5. top production risks