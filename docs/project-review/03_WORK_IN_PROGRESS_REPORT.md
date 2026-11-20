# CareerPilot — Work In Progress Report

Review date: 1 November 2026

## Overall status

CareerPilot has progressed from an architecture proposal to an implemented local prototype with persistent backend collection and controlled application execution. Core ADK/CrewAI, A2A, MCP and Pydantic integration is present. Full architectural comparison, production reliability, distributed telemetry and cloud deployment remain incomplete.

## Work completed to date

- **Candidate workspace:** saved verified profile, resume/project context, preferences and reusable answers; PDF upload prefills six field groups and clears confirmation.
- **Backend job pool:** scheduled collection while services run, URL deduplication, observation history, freshness/expiry handling and a persistent application preparation queue.
- **Discovery and assessment:** fixture sources, Greenhouse and optional JobSpy; immutable evidence references; fit scoring and deterministic eligibility constraints. Unknown live requirements remain handoffs.
- **Agent collaboration:** ADK supervision/coordinator and reviewer, remote CrewAI analyst/writer, A2A transport, typed contracts and recorded per-agent outputs.
- **Application preparation:** actual inspected questions drive answers; search no longer generates speculative drafts. Evidence-backed answer composition and bounded review/revision exist.
- **Controlled browser workflow:** Playwright behind Forms MCP; inspect/fill/read-back, upload, review snapshot, approval and a controlled receipt. A Workday adapter is implemented with manual login/handoffs.
- **Controls and visibility:** immutable hash-checked artifacts, scoped references, stale-approval rejection, duplicate prevention, submission kill switch, persisted events and dashboard activity/latency views.

## Verification evidence and its limits

| Evidence layer | Recorded observation | What it establishes |
|---|---|---|
| Historical control suite | Latest feature documentation records 114 passed, one skipped | Regression coverage reported after resume prefill; see current rerun in REVIEW_README.md |
| Actual model execution | Run bbef873b94794a558c38d678ae5613d3: analyst, writer and reviewer verified; pass; zero revisions; 15.23 seconds | One successful Gemini model chain on synthetic input, with token usage and cost unavailable; not a benchmark |
| Cross-service protocols | Historical ADK → MCP → A2A → CrewAI smoke evidence and later localhost fixture chains | Real transport/framework integration under documented conditions; fixture inference is not model-quality evidence |
| Browser protocol demo | Forms MCP + Chromium on loopback portal: exactly one mock receipt, 1.97 seconds | Controlled browser/tool execution; not a live employer application |
| Live discovery | Recorded JobSpy read-only search returned one listing; earlier Greenhouse read verification recorded | Limited live retrieval; not universal source coverage or verified job eligibility |
| Resume prefill GUI | Six field groups populated, preferences preserved, confirmation cleared; profile not saved | Observed GUI behavior for the supplied document; no candidate content reproduced here |

These observations come from repository documents and saved execution reports inspected for this review. Model/browser demonstrations were not rerun to prepare the documents. Earlier provider failures and missing-credential attempts are historical and do not negate the later successful synthetic model-chain record.

## Coverage against the eleven user-supplied project criteria

The eleven criteria supplied by the user are the authoritative rubric. PostgreSQL, production multi-tenancy and a specific cloud vendor are project choices or hardening goals, not extra rubric requirements. Statuses indicate criterion coverage, not a numerical grade. Covered means demonstrated for the local prototype; partial means a required part remains; pending means the main deliverable lacks execution evidence.

| # | Criterion | Status | Progress so far / remaining work |
|---|---|---|---|
| 1 | Blackboard/context sharing and alternatives | Partial | Intermediate outputs feed subsequent agents through shared immutable SQLite artifacts; a different messaging architecture, such as peer-to-peer, still needs implementation and comparison |
| 2 | At least two external tools via MCP | Covered | Jobs and Documents MCP used; Forms MCP additionally exercised with Chromium |
| 3 | Pydantic structured outputs | Covered | Typed contracts, artifact references, validation and JSON reports |
| 4 | Agentic patterns | Partial | Sequential/parallel discovery and fixed supervision exist; comparative hierarchical, parallel and sequential evaluation remains; ReAct is a proposed prompt/tool-use comparison |
| 5 | Callback monitoring | Covered | Callbacks record intermediate outputs, execution and errors; dashboard latency heat maps exist; measured operation-by-run heat maps within each agent remain a planned extension |
| 6 | A2A interoperability | Covered | ADK-to-CrewAI remote delegation and recorded cross-service execution |
| 7 | CrewAI and ADK only | Covered | Agent roles use these two frameworks; MCP/A2A are integration protocols |
| 8 | Security and guardrails | Partial | Typed validation, evidence/eligibility checks, approval and injection controls exist; systematic prompt-structure/content variations, abusive-persona cases and attack evaluation remain |
| 9 | Observability and provenance | Partial | Persisted audit events and artifact lineage exist; complete cross-service tracing remains; OpenTelemetry is the proposed implementation |
| 10 | End-to-end evaluation, cost and time | Partial | Individual runs and timings exist; labeled dataset, roughly 40 end-to-end runs across variations, cost/runtime accounting and boxplots remain |
| 11 | Cloud deployment | Pending | Docker/Compose supplied; an executed cloud deployment with a demonstrable endpoint remains; PostgreSQL and recovery checks are additional project gates |

Summary: 5 covered, 5 partial and 1 pending. This is a qualitative coverage classification, not a claim that a percentage of the project is complete.

## Work currently requiring completion

Prioritize reliable task persistence and restart recovery, one supported live form validation, four comparable architecture modes and two prompt strategies, distributed telemetry, a labeled evaluation dataset and the full 40-run pilot. Then validate PostgreSQL/container operation and complete an authenticated cloud demonstration. The updated project plan defines proposed sequencing and acceptance gates.

## Constraints

No real employer application has been demonstrated. Live unattended backend applying has not been verified. The system remains a single-user/control-worker prototype. Unknown job requirements can prevent automatic preparation. Browser session recovery and uncertain submissions require manual reconciliation. One model demonstration does not establish general agent quality, production readiness or comparative architectural superiority.

## Source and evidence index

- User-supplied eleven project criteria (current conversation), used as the authoritative review rubric.

- README.md; CareerPilot_Architecture.md, sections 11–16; docs/ARCHITECTURE.md.
- docs/PRODUCT_WORKFLOW.md; docs/BACKGROUND_JOB_POOL.md.
- docs/FIT_ANALYST.md; docs/APPLICATION_WRITER.md; docs/APPLICATION_REVIEWER.md.
- docs/DISCOVERY_AND_BROWSER.md; docs/VERIFICATION.md; docs/AGENT_IMPLEMENTATION_PLAN.md.
- data/agent-evaluations/bbef873b94794a558c38d678ae5613d3/report.json.
- data/agent-evaluations/discovery-browser-validation.json; background-pool-validation.json; resume-prefill/report.json.

Raw evaluation bundles are local/private and may be gitignored. Review documents reproduce only aggregate results and technical identifiers, without candidate details or credentials.
