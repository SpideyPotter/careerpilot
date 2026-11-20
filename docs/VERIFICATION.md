# Local acceptance — 17 November 2026

- The Chromium-enabled control suite passed 144 tests. The one CrewAI test
  skipped by the control environment passed in the separate research environment.
- Fixture and Gemini 3.5 Flash Lite smoke runs passed through real ADK and CrewAI
  processes, A2A 0.3, both MCP servers, and Chromium. They used isolated SQLite
  databases and signed-in test accounts. A second account received 404 for the
  first account's run. Each smoke run verified the resume upload, approval,
  controlled receipt and duplicate rejection. Zero employer submissions occurred.
- A separate live-model reviewer run returned `needs_input` for a synthetic case
  with an unanswered required question.
- The fixture discovery pilot recorded 40 completed runs across sequential and
  parallel discovery. The separate four-trial agent benchmark produced the
  expected reviewer decisions and generated charts. Both used synthetic inputs.
- Git provenance was unavailable in this workspace snapshot. The benchmark
  recorded null Git metadata and preserved its dataset and source hashes.

# Local product acceptance — 10 November 2026

The current product is shortlist-first; it does not create an application draft
as a search side effect. The smoke command now verifies that behavior and uses a
real Chromium session against a controlled loopback portal for application steps.

Executed with `.venv-browser` (control) and `.venv-review-crew` (research):

- Final regression suite after UX changes: **145 passed, 1 skipped**. Includes
  actual browser UI → authenticated API → controlled portal.
- Updated `scripts/smoke.py`: **PASS**, with separate Google ADK and CrewAI
  processes, official A2A transport, Documents and Jobs MCP, seven deduplicated
  jobs, 13 discovery/assessment audit events and a persisted shortlist.
- Smoke browser steps: actual form inspection, verified name/email/country fill,
  PDF upload, next-step answer, payload read-back/review, rejection before approval,
  exact-snapshot approval, observed controlled receipt and duplicate rejection.
  Exactly one controlled portal submission; **zero employer submissions**.
- Both smoke services use a temporary working directory/database and random
  local ports; uploads and browser artifacts are removed on completion.
- Reviewer generation now constrains citation values to supplied artifact IDs.
  Mocked-model tests verify schema construction; post-response validation still
  rejects invented IDs. The live-model acceptance results below are separate.
- A fresh four-trial model batch using the existing configured Gemini model
  failed: three provider overload responses (503), one provider timeout (504).
  Retained at `data/agent-evaluations/local-acceptance-20261110/`. These failures
  are not counted as successful model execution or reviewer improvement.
- The user-requested retry also failed all four trials with three 503 responses
  and one 504 response. Retained separately at
  `data/agent-evaluations/local-acceptance-20261110-retry/`. Neither of these
  original-model batches reached successful review.
- Launcher regression checks cover explicit model selection, fixture defaults
  even with a provider key present, and externally supplied service credentials
  without requiring an existing `.env` file. `git diff --check` passes.

## Live Gemini acceptance

After the user authorized model selection using the existing key, the API model
list and bounded generation probes were used to find a working alternative.
The selected model is **Gemini 3.5 Flash Lite**, configured locally as
`CP_CREW_MODEL=gemini/gemini-3.5-flash-lite` and
`CP_REVIEW_MODEL=gemini-3.5-flash-lite`, with `CP_INFERENCE=model` and a
60-second model request timeout. Credentials were retained in local configuration.

- **4/4 successful real-model agent trials**, two frozen synthetic scenarios
  (complete and missing work authorization) × two prompt styles × one repetition.
  Complete cases passed; missing-fact cases returned `needs_input`. Real ADK →
  A2A → CrewAI analyst/writer → independent ADK review executed. Results:
  `data/agent-evaluations/local-acceptance-gemini35lite-20261110/`.
- **Model-backed product smoke: PASS**, using `scripts/smoke.py --inference model`:
  separate services, both MCP servers, seven jobs assessed by the real model,
  authenticated APIs, then the controlled Chromium upload/fill/review/approval/
  receipt flow. Exactly one local portal submission; zero employer submissions.
- Product ranking now retries transient provider failures at most once, reusing
  immutable discovery artifacts. Regression tests verify recovery, exhausted
  retries and immediate rejection of invalid evidence.
- Running local dashboard: health 200, profile and job-pool navigation rendered,
  no uncaught browser errors, no profile modification during inspection. Evidence:
  `data/agent-evaluations/local-product-ui-20261110/`.

Additional Flash-only and mixed-model batches are retained separately. These
exploratory failures are not pooled with the successful Lite batch or relabeled.
Four successful synthetic trials establish execution for these cases, not broad
recruiting quality or guaranteed provider availability. No billing total is claimed.

## Live sources and persistent questions

Remotive, Jobicy and Arbeitnow public feeds returned actual listing data through
the new adapters. The profile can select multiple sources; all three were added
alongside the existing saved choices without changing candidate facts.
The Chromium regression now verifies an inline employer answer, a rejected resume
upload, its persistent notice after a reload, successful re-upload, and the
controlled approval/receipt flow. Fixture protocol smoke also passed after these
changes. See [source and notification verification](LIVE_SOURCES_AND_NOTIFICATIONS.md).

India-source follow-up: official Razorpay and Freshworks sources and Himalayas'
explicit India filter completed actual MCP searches with 2, 4 and 12 engineer
matches respectively for India within a 30-day window. Source errors were empty.
They were enabled alongside Naukri and the saved existing sources. No worldwide-only
listing was counted as explicitly India-based. Detailed evidence and limits are
in `data/agent-evaluations/india-sources-20261110/live-mcp.json` and the linked guide.

Fixture mode verifies framework execution, protocols and browser controls. It
does not establish agent prose quality, live-source availability, arbitrary ATS
support or successful employer submission. Historical measurements below refer
to earlier code and should not be used as current acceptance results.

# Historical build verification — CareerPilot v0.1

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
