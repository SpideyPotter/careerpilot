# Build verification — CareerPilot v0.1

Checked 22 October 2026 on Python 3.12 / Linux.

## Passed

- **16 control tests**, including strict profile validation, run-scoped artifact references, immutable/idempotent writes, hash integrity, unapproved submission rejection, stale/expired approval rejection, approval invalidation on edits, optimistic concurrency, duplicate prevention across runs, receipt evidence, prompt-injection handling, hard experience constraints and explicit crash recovery.
- **Real cross-process end-to-end smoke test**: Google ADK supervisor → Documents and Jobs MCP servers → A2A 0.3 request → CrewAI task/guardrail/callback → shared blackboard → application review/approval → mock receipt.
- Eight source fixture records deduplicated to **seven jobs**. The tested workflow recorded **19 audit events** before approval/submission events.
- The smoke test checked API authentication, blocked submission before approval and verified that a repeated mock submission returns the same receipt.
- Real PDF text extraction through the Documents MCP server returned the expected text and retained `verified=false`.
- Both isolated framework environments passed `pip check`. Dependency snapshots are included separately.
- Python compilation, JavaScript syntax and Git whitespace checks passed.

## Not claimed

- No paid LLM was used. Fixture inference is deterministic; these checks validate orchestration and controls, not model quality.
- No live employer application was submitted, and no real browser autofill was executed. The submission destination is a database-backed mock ledger.
- No browser rendering/accessibility QA was performed; Chromium was unavailable. The UI JavaScript syntax and HTTP asset serving were checked.
- Docker and PostgreSQL integration were not executed because Docker was unavailable. The tested persistence backend is SQLite.
- Cloud resources were not created and no deployment URL exists yet.
- The 40-run pilot script is provided but has not been run. No performance boxplot or comparative quality result has been fabricated.
- Distributed OpenTelemetry export, production task leases/outbox, P2P context exchange, hierarchical model planning, prompt/persona experiments and multi-tenant security remain future implementation work.

The README distinguishes implemented capabilities from the original architecture's later milestones.
