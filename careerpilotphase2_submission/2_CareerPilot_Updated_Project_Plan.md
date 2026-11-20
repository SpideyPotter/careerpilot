# CareerPilot

Updated Project Plan — Progress vs Plan

Phase 2 review | Status reviewed: 2 November 2026

Week 5 review format; week allocations below are proposed planning targets, not verified elapsed project weeks.

| Name | Reg. No. | Section |
|---|---|---|
| Ravindra Reddy | 230480 | CSE 3 |
| Sai Siddhartha | 230634 | CSE 3 |
| Sirisha | 230643 | CSE 3 |
| Abhiram | 230633 | CSE 3 |

## 1. Status at a glance

CareerPilot has an implemented local prototype covering candidate intake, persistent job discovery, evidence-based shortlisting, ADK–CrewAI delegation, application writing/review and controlled browser execution. Monitoring and evaluation are in progress. A recorded pilot completed 40 fixture and 40 model trials; model task success was 20/40. Comparative architecture experiments, cloud deployment and final review evidence remain unfinished.

An original dated weekly baseline has not been supplied. Therefore, the five-phase mapping below is a proposed reporting framework, and neither an overall completion percentage nor an on-schedule claim is asserted. Implemented components are distinguished from full phase acceptance.

| Phase (proposed plan) | Target allocation | Status | Progress / acceptance gap |
|---|---|---|---|
| Phase 1 — Planning & Design | Week 1 | Documented baseline | Architecture, workflow and assessment targets documented; team ownership and calendar dates need confirmation. |
| Phase 2 — Core Agent Build | Weeks 2–4 | Local prototype implemented | ADK supervisor/reviewer, CrewAI analyst/writer, A2A and Blackboard operate together; durable distributed recovery and architecture comparison remain open. |
| Phase 3 — Evidence & Tooling Integration | Weeks 3–5 | Implemented with limits | PDF extraction, candidate/project evidence, job pool and Jobs/Documents/Forms MCP; controlled browser flow demonstrated, arbitrary employer operation unverified. |
| Phase 4 — Observability & Evaluation | Weeks 5–6 | In progress | Callbacks, provenance and 40-trial batches recorded; citation correction, comparative configurations and fuller usage reporting remain. |
| Phase 5 — Testing, Deployment & Report | Weeks 6–7 | Partly started | Local tests and controlled demonstrations exist; authenticated cloud deployment, recovery verification and final report/demo remain. |

## 2. Progress vs plan, deliverable by deliverable

Owners in this report are proposed assignments consistent with the updated synopsis. They require team confirmation and do not assert individual completed contributions.

| Planned deliverable | Proposed owner | Status | What was delivered / what is left |
|---|---|---|---|
| Supervisor orchestration and application review | Ravindra Reddy | Implemented with limits | ADK workflow coordinates delegation and review; one writer revision is allowed. A hierarchical LLM-planning comparison and durable protocol recovery remain. |
| Fit Analyst | Sai Siddhartha | Implemented | CrewAI assesses jobs using profile, resume and project evidence, with typed eligibility/fit results. Broader matching-quality evaluation remains. |
| Application Writer and answer grounding | Sai Siddhartha | Implemented with limits | Constrained evidence-backed answers address observed form questions; missing facts require input. Unrestricted creative tailoring is not claimed. |
| Candidate intake and persistent discovery | Abhiram | Implemented with limits | PDF prefill, saved preferences, job observations, deduplication/freshness and Greenhouse/JobSpy integrations. Source coverage and unknown requirements remain constrained. |
| Messaging: MCP, Blackboard and A2A | Abhiram | Implemented and exercised locally | Jobs/Documents/Forms MCP, SQLite artifact storage and authenticated ADK–CrewAI A2A handoffs. PostgreSQL integration and durable A2A task reconciliation remain. |
| Browser inspection, filling and approval | Abhiram | Controlled demonstration | Forms MCP/Playwright, supported field mapping, read-back, document binding, approval and receipt/uncertainty controls. Real employer submission is unverified. |
| Guardrails and structured outputs | Sai Siddhartha / Ravindra Reddy | Implemented; validation ongoing | Pydantic contracts, artifact validation, eligibility handoffs and approval protections. Reviewer citation generation needs correction and a new model batch. |
| Run tracing, callbacks and provenance | Sirisha | In progress | Activity events, timing, latency views and artifact lineage exist. Distributed tracing, fuller per-agent analysis and complete usage coverage remain. |
| Repeated model evaluation | Sirisha | Initial pilot executed | 40/40 fixture tasks and 20/40 model tasks succeeded. All 20 missing-sensitive-fact model cases failed reviewer citation validation. Preserve results and rerun after correction. |
| Architecture and prompt comparison | Ravindra Reddy / Sai Siddhartha / Sirisha | Partial / planned | Structured versus evidence-first prompts compared within one architecture; sequential/parallel discovery exists. Hierarchical, direct-message and bounded ReAct comparisons remain. |
| End-to-end testing and recovery | All | Partial | Recorded local protocol and controlled browser tests exist. Full product, restart/recovery and cloud verification remain separate gates. |
| Cloud deployment, final report and demo | Abhiram / All | Planned | Container configuration supplied; deployed endpoint, cloud evidence and final comparative report pending. |

## 2.1 Revisions to the plan and why

Framework and interoperability requirements. The implementation uses Google ADK and CrewAI, with A2A between services and shared Blackboard state. A prior migration from LangGraph is not claimed because it is not established for CareerPilot.

Backend-first discovery. Saved candidate data and preferences now drive a persistent job pool while services run. Collection no longer depends on keeping the dashboard open or manually starting each search.

Evidence and preparation boundaries. Resume extraction requires user confirmation, and project evidence informs matching. Search ends at a shortlist. Writing begins only when an inspected application form asks a question, reducing speculative drafts and unsupported answers.

Browser approval and uncertainty. Controlled browser inspection, filling and read-back support exact-payload approval. Unknown controls or facts cause handoff; uncertain submissions require reconciliation rather than automatic repeat attempts.

Evaluation expanded from fixture plumbing to model execution. The recorded model pilot exposed reviewer citation failures. Corrective work and a fresh unchanged-dataset batch are now prerequisites to broader claims. The completed prompt comparison is not a ReAct or architecture comparison.

Deployment retained as a completion gate. Local containers are preparation, not deployment evidence. Cloud provider/project, region, access configuration and spending limits must be confirmed before provisioning.

## 3. Effect on the schedule

The available evidence does not establish whether the project is ahead of or behind its original schedule. The proposed Week 6–7 plan is conditional on resolving reviewer citations, confirming team availability and obtaining model/deployment configuration. It must be re-baselined with actual calendar dates before being treated as a commitment.

The immediate critical path is citation correction → regression checks → fresh model batch → comparative evaluation → final evidence/report. Cloud preparation can proceed alongside evaluation, with deployment acceptance dependent on authentication, persistence and recovery verification. If those gates cannot be completed within the proposed window, revise the submission scope and dates explicitly.

Model runs require confirmed provider/model choices, locally configured credentials and a spending limit. The recorded pilot used Gemini 3.1 Flash Lite through both frameworks; this is historical configuration, not automatic approval for future paid runs. Deployment requires a selected platform and project. Secrets must be supplied through local environment configuration or a secret manager and excluded from reports and source control.

## 4. Plan for the remaining weeks

The following targets are proposed. Acceptance evidence, rather than the week label, determines completion.

| Task | Phase | Proposed owner | Target | Acceptance evidence |
|---|---|---|---|---|
| Correct reviewer citation generation and run regression checks | 4 | Ravindra Reddy / Sirisha | Week 6 | Findings cite immutable input artifact IDs; missing-fact cases preserve the required handoff. |
| Repeat the existing 40-trial model pilot | 4 | Sirisha | Week 6 | New retained batch on the unchanged dataset, all failures counted, comparison against the original 20/40 result. |
| Implement and validate comparable experimental configurations | 4 | Ravindra Reddy / Abhiram | Week 6 | Sequential Blackboard, parallel discovery, bounded supervisor and direct A2A intermediate passing use equivalent contracts and permissions. |
| Run architecture/prompt pilot | 4 | Sirisha / Sai Siddhartha | Weeks 6–7 | Proposed 4 configurations × 5 scenario families × 2 prompt strategies = 40 recorded attempts, only after configurations pass validation. |
| Add bounded reasoning prompts and content variation | 4 | Sai Siddhartha | Weeks 6–7 | Distinct strategy identifiers, fixed tools/budgets and labeled neutral/adversarial cases; additional runs counted separately. |
| Complete latency, failure and usage reporting | 4 | Sirisha | Weeks 6–7 | Per-agent latency views and runtime/score plots; cost plots only when supported by complete priced usage. Missing values remain unavailable. |
| Verify controlled product flow and restart/recovery | 5 | All | Weeks 6–7 | Intake through shortlist and controlled application outcome or correct handoff; stale approval, duplicate delivery and uncertain outcomes checked. |
| Validate storage and deploy authenticated cloud demo | 5 | Abhiram | Week 7, conditional | Confirmed platform; HTTPS, private internal services, secret configuration, persistence and restart/restore evidence. |
| Final report and demonstration | 5 | All | Week 7, conditional | Reproducible commands, sanitized evidence, measured results, limitations and coverage of the eleven assessment criteria. |

The 40-run architecture matrix is proposed work and is separate from the completed 40-trial fixture and model batches. Evaluation uses synthetic candidate/job/form inputs and excludes real employer submissions. Expansion to repeated larger batches depends on time, rate limits and budget.

## 5. Risks and mitigation

| Risk | Mitigation |
|---|---|
| Reviewer outputs cite field paths rather than valid artifacts | Correct citation construction, add targeted regression checks and execute a new batch; preserve original failed outcomes. |
| Provider rate limits, outages or unavailable credentials | Confirm local secret configuration and model choices before running; bound requests/retries, batch runs and keep fixture demonstrations separately labeled. |
| Unsupported facts or unknown eligibility | Retain needs_input outcomes, ground claims in confirmed evidence and keep deterministic checks alongside model review. |
| Stale job listings or source failures | Preserve first/last-seen history, distinguish retrieval failure from an empty board and recheck availability before application execution. |
| Browser changes, login or unsupported controls | Validate controlled fixtures and supported adapters; hand off when controls cannot be verified. |
| Duplicate submission or a missing receipt | Bind approval to actual values/documents, persist execution state and require reconciliation after uncertain outcomes. |
| Framework dependency conflicts | Keep ADK and CrewAI in separate supported environments, retain dependency snapshots and run relevant integration checks. |
| Cloud access, billing or persistence delays | Confirm platform/project/budget early; validate authentication, storage and recovery. Retain the local demo while reporting cloud work as pending. |
| Missing token data gives misleading cost totals | Report usage coverage, retain nulls for missing values and distinguish tariff estimates from actual billing. |
| Proposed Week 6–7 scope exceeds available time | Confirm owners and dates, prioritise citation reliability and evidence gates, and re-baseline unfinished comparisons/deployment explicitly. |

Evidence note

Status is based on repository workflow/integration documentation and benchmarks/RESULTS-v1.md. The recorded pilot is an agent-workflow evaluation, excluding live discovery, GUI latency and employer submission. This document update does not rerun application tests, model inference or cloud deployment.
