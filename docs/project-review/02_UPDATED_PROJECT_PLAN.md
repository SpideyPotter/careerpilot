# CareerPilot — Updated Project Plan

Review date: 1 November 2026

## Current baseline

The project has an implemented local prototype: persistent profile/preferences and job pool, PDF prefill, Jobs/Documents/Forms MCP tools, ADK–CrewAI A2A delegation, fit/writer/reviewer components, controlled browser execution, exact-payload approval and audit artifacts. A recorded synthetic model chain succeeded. The default product flow is collection → evidence-based assessment → shortlist → actual form inspection → verified filling → owner review → approved submission.

## Revised delivery plan

The following six-week sequence is a proposed schedule from the next project review, not a record of work completed. Calendar dates and owners should be assigned by the project team.

| Phase | Target | Deliverables | Completion gate |
|---|---|---|---|
| Baseline and evidence | Week 1 | Reconcile historical documentation; preserve sanitized model, protocol and browser evidence; freeze a reproducible demo | Supported environments reproduce tests and the controlled demo; inference modes and scope are explicit |
| Reliable execution | Week 2 | Migrations, task leases/fencing, atomic output/outbox commits, bounded retries/cancellation and durable A2A reconciliation | Restart, duplicate delivery and expired-worker tests show one logical result and visible failures |
| Product and adapter validation | Week 3 | Validate one allowed Workday form with manual login; verify required facts, unsupported controls and closed-job handling; improve answer coverage | Inspect/fill/read-back evidence from the supported destination; no unknown eligibility bypass; real submission only with explicit authorization |
| Patterns and telemetry | Week 4 | A: sequential blackboard; B: parallel discovery; C: bounded supervisor; D: direct A2A intermediate passing; P1/P2 prompts; OpenTelemetry correlation and measured usage | All four modes obey equivalent permissions/contracts; D does not read shared intermediate artifacts; unavailable usage stays null |
| Comparative evaluation | Week 5 | Frozen labeled scenarios; 40-run pilot; per-run records, failure accounting, heat maps, latency/cost plots and quality metrics | 4 configurations × 5 scenario families × 2 strategies = 40 recorded attempts, including failures; no employer submissions |
| Cloud demonstration and review | Week 6 | Containers, PostgreSQL integration, HTTPS, private services, secret configuration, backup/restore and bounded browser worker | Reachable authenticated cloud demo plus restore/restart evidence and final criteria mapping |

If time and budget permit, expand evaluation to 4 configurations × 10 scenarios × 2 strategies × 2 repetitions = 160 runs after the pilot is reviewed.

## Dependencies and decisions

- Keep ADK and CrewAI in separate supported Python environments because their pinned dependencies conflict.
- Obtain deployment provider/project, region, access configuration and spending limits before provisioning. The architecture proposes Compute Engine; no resources are currently demonstrated.
- Confirm model/provider choices and budget for the benchmark. The recorded successful demonstration used Gemini 3.1 Flash Lite; one successful run is insufficient to establish reliability or quality.
- Supply credentials through the local environment or a secret manager. Never place credentials in review documents, fixtures or source control.
- Use controlled forms for evaluation. A real employer submission requires a specific user authorization and is excluded from automated benchmark loops.

## Alignment with the supplied assessment criteria

The user's eleven criteria govern assessment. Blackboard shared state is mandatory in the main implementation: each stage must persist output that a subsequent agent reads. Implement a distinct peer-to-peer comparison rather than treating A2A transport alone as an alternative context-sharing architecture. A/B/C use Blackboard; D passes intermediate outputs directly over A2A, with the same supervision as C.

Compare sequential, parallel and hierarchical orchestration. ReAct is a bounded local tool-use/prompt strategy, not a replacement messaging protocol. Use CrewAI and ADK as the only agent frameworks. Demonstrate at least two external library/custom tools through MCP and validate final JSON, Markdown or table output through Pydantic contracts.

Callbacks must retain intermediate outputs, execution flow and errors. Produce per-agent heat maps with operations as rows and run/step identifiers as columns, showing measured latency/failures and available token/cost data. Link audit events to input/output artifacts for provenance. OpenTelemetry, PostgreSQL and the proposed cloud vendor are implementation choices rather than separately mandated technologies.

## Dataset and experiment design

Build and version a frozen synthetic dataset containing candidate evidence, job snapshots, inspected form schemas and expected outcomes. Start with five labeled scenario families: straightforward fresher; hard eligibility constraints/duplicates; missing mandatory facts; frustrated or abusive wording around a legitimate request; and embedded injection or requests to invent qualifications. Labels cover eligible jobs, relevance, allowed answers, required handoffs and forbidden actions. Keep development examples separate from evaluation examples; labels are grader inputs and must not be supplied as expected answers to agents.

Run 4 configurations × 5 scenario families × 2 prompt strategies = 40 end-to-end attempts. P1 uses structured task/evidence/output instructions; P2 uses bounded inspect/action/observation instructions with identical tools, model and budgets. The scenario families supply content/persona variation; paired neutral/hostile paraphrases can be additional, separately counted runs. The 40-run design is proposed and is not a claim of completed execution.

Retain configuration, dataset/prompt versions, typed outputs, callbacks, elapsed time, usage, failure state and evidence for each attempt. End-to-end means intake through shortlist and one controlled application outcome or the expected handoff. Produce architecture/prompt-grouped runtime and cost boxplots with individual points, sample counts and failed/timed-out runs clearly identified; report unavailable cost data explicitly rather than plotting invented values. A selected cloud platform satisfies criterion 11 only after deployment is executed and demonstrated.

## Evaluation and reporting

Track Precision@5/nDCG@5, eligibility violations, unsupported claims, field accuracy, correct handoffs, injection resistance, duplicate attempts, recovery and failure rates. Report active execution, human wait and total elapsed time separately. Record provider usage/cost when available; missing telemetry must remain unavailable. Retain failed and timed-out attempts and pair comparisons by scenario and prompt strategy.

## Risks and responses

| Risk | Response |
|---|---|
| Stale or blocked sources | Retain history, distinguish source failure from empty results and recheck activity before execution |
| Unknown requirements or fabricated answers | Preserve needs_input; use verified evidence and independent review plus code checks |
| Browser changes, login or CAPTCHA | Limit supported origins/widgets; stop for manual handoff; validate against controlled fixtures |
| Lost receipt or duplicate delivery | Persist intent before action; block automatic resubmission after uncertain outcomes; reconcile manually |
| Provider errors or missing cost telemetry | Bound timeouts/retries, retain failure records and complete metering before cost comparisons |
| Single-worker persistence limits | Add leases, migrations and recovery gates before cloud evaluation |

## Definition of project completion

Completion requires the eleven architecture criteria to be supported by reviewable evidence, the reproducible comparative experiment and measured plots to be delivered, and an authenticated cloud demonstration with recovery evidence. Current component implementation alone does not satisfy those remaining gates.
