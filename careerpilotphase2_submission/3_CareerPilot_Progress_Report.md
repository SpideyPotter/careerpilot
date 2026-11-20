# CareerPilot

Work-in-Progress Report — Phase 2

Agentic AI Course | Status as of 2 November 2026

| Name | Reg. No. | Section |
|---|---|---|
| Ravindra Reddy | 230480 | CSE 3 |
| Sai Siddhartha | 230634 | CSE 3 |
| Sirisha | 230643 | CSE 3 |
| Abhiram | 230633 | CSE 3 |

## 1. Summary

CareerPilot helps a candidate maintain verified profile and project information, discover jobs, assess eligibility and fit, and prepare an application for a selected job. Google ADK coordinates the workflow and independent review; CrewAI performs fit analysis and constrained answer preparation. Shared Blackboard artifacts, MCP tools and A2A communication connect the stages. The product flow is collection → assessment → shortlist → actual form inspection → supported filling → review → explicitly approved submission.

Where we stand. An implemented single-user local prototype supports backend job collection, evidence-based shortlisting, real cross-service protocols and controlled browser execution. Five review requirements are covered for the local prototype, five are partial and cloud deployment is pending. A recorded pilot executed 40 fixture trials and 40 real-model trials; 20/40 model tasks succeeded. Full architectural comparison, complete cross-service telemetry and live employer operation have not been demonstrated.

| Item | Recorded status |
|---|---|
| Review requirements | 5 covered, 5 partial, 1 pending; details in Section 4. |
| Working prototype | Dashboard/API, persistent job pool, ADK/CrewAI services, MCP tools and controlled browser workflow. |
| Automated tests | Latest benchmark summary records 120 passed and 1 skipped; not rerun to prepare this document. |
| Benchmark runs | Successful 40-trial fixture batch plus completed 40-trial model batch; 40/40 and 20/40 task success respectively. |
| Model scope | Synthetic agent-workflow pilot; excludes live discovery, GUI latency and employer submission. |
| Code and evidence | Current CareerPilot workspace; source map in Appendix A. No remote repository URL or release commit is asserted. |

## 2. Progress vs Plan

Planning and the core local workflow are documented and implemented, with candidate evidence, discovery tools and controlled application execution integrated. Monitoring and evaluation are in progress: callbacks and provenance exist, and a model pilot has exposed a reviewer citation failure requiring correction. Cloud deployment, fuller recovery verification and final comparative experiments remain unfinished.

The accompanying Updated Project Plan uses a proposed five-phase, seven-week reporting framework. The original dated weekly baseline and actual individual assignments have not been supplied, so this report does not assert schedule adherence or a completion percentage. Proposed remaining tasks include citation correction, a fresh pilot batch, architecture/prompt comparisons, telemetry and an authenticated cloud demonstration.

## 3. System as Built

Figure 1. Logical workflow: Candidate/dashboard → ADK supervisor → Jobs/Documents MCP → Blackboard → A2A → CrewAI Fit Analyst → shortlist; selected job → Forms MCP inspection → question-specific CrewAI writing → ADK review → actual-value read-back → human approval → controlled browser outcome. Outputs and evidence references persist throughout. The browser path is controlled; arbitrary employer submission is unverified.

| Component | Framework / technology | Responsibility | Code |
|---|---|---|---|
| Supervisor | Google ADK custom workflow agent | Candidate validation, discovery coordination and remote delegation; deterministic coordination, not an autonomous LLM planner. | careerpilot/agents/supervisor.py |
| Fit Analyst | CrewAI | Evidence-based job assessment with eligibility and structured explanations. | careerpilot/agents/fit_analyst.py |
| Application Writer | CrewAI | Constrained answers grounded in verified claims and actual question schemas. | careerpilot/agents/application_writer.py |
| Application Reviewer | Google ADK | Independent output/evidence checks, at most one writer revision, missing-input or failure outcomes. | careerpilot/agents/application_reviewer.py |
| A2A link | Official A2A SDK | Authenticated ADK–CrewAI requests and result references. | careerpilot/a2a_client.py; careerpilot/a2a_server.py |
| Blackboard | SQLAlchemy / SQLite | Immutable artifacts, hashes, application state, approvals, events and mock receipts; SQLite is the tested backend. | careerpilot/store.py |
| Candidate workspace and job pool | Python backend / dashboard | Saved candidate data/preferences, resume prefill, scheduled observations, freshness and preparation queue. | careerpilot/resume_parser.py; job_pool.py; pool_service.py |
| Tools | MCP servers | Jobs, profile/document validation, PDF extraction and controlled form operations. | careerpilot/mcp_servers/ |
| Browser execution | Playwright / Forms MCP | Inspection, supported filling, upload/read-back, approval binding and receipt/uncertainty handling. | careerpilot/browser/ |
| Guardrails and output contracts | Pydantic / policy checks | Typed outputs, evidence/eligibility constraints, reference integrity and restricted actions. | careerpilot/contracts.py; policy.py; security.py |
| Observability and evaluation | Persisted events / dashboard / benchmark scripts | Activity, timing, provenance, frozen trial outputs and aggregate reports. | careerpilot/evaluation.py; static/; scripts/benchmark_agents.py; scripts/report_benchmark.py |

## 4. Requirement Coverage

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
| 10 | End-to-end evaluation, cost and time | Partial | 10 labeled cases, 40 fixture + 40 model agent-workflow trials and boxplots recorded; full product E2E, architecture comparisons and complete cost coverage remain |
| 11 | Cloud deployment | Pending | Docker/Compose supplied; an executed cloud deployment with a demonstrable endpoint remains; PostgreSQL and recovery checks are additional project gates |

Summary: 5 covered, 5 partial and 1 pending. This is a qualitative coverage classification, not a claim that a percentage of the project is complete.

## 4.1 Blackboard/context sharing and alternatives

Status: Partial.

Intermediate outputs feed subsequent agents through shared immutable SQLite artifacts; a different messaging architecture, such as peer-to-peer, still needs implementation and comparison.

Evidence: careerpilot/store.py; agents/supervisor.py; a2a_client.py.

## 4.2 At least two external tools via MCP

Status: Covered.

Jobs and Documents MCP used; Forms MCP additionally exercised with Chromium.

Evidence: careerpilot/mcp_servers/jobs.py, documents.py, forms.py; docs/DISCOVERY_AND_BROWSER.md.

## 4.3 Pydantic structured outputs

Status: Covered.

Typed contracts, artifact references, validation and JSON reports.

Evidence: careerpilot/contracts.py; agent extension contracts; saved report.json files.

## 4.4 Agentic patterns

Status: Partial.

Sequential/parallel discovery and fixed supervision exist; comparative hierarchical, parallel and sequential evaluation remains; ReAct is a proposed prompt/tool-use comparison.

Evidence: careerpilot/agents/supervisor.py; CareerPilot_Architecture.md sections 11–12.

## 4.5 Callback monitoring

Status: Covered.

Callbacks record intermediate outputs, execution and errors; dashboard latency heat maps exist; measured operation-by-run heat maps within each agent remain a planned extension.

Evidence: ADK supervisor callbacks; CrewAI task callbacks; dashboard activity and events.

## 4.6 A2A interoperability

Status: Covered.

ADK-to-CrewAI remote delegation and recorded cross-service execution.

Evidence: careerpilot/a2a_client.py; a2a_server.py; benchmarks/RESULTS-v1.md.

## 4.7 CrewAI and ADK only

Status: Covered.

Agent roles use these two frameworks; MCP/A2A are integration protocols.

Evidence: pyproject.toml; careerpilot/agents/.

## 4.8 Security and guardrails

Status: Partial.

Typed validation, evidence/eligibility checks, approval and injection controls exist; systematic prompt-structure/content variations, abusive-persona cases and attack evaluation remain.

Evidence: careerpilot/policy.py; security.py; browser/ledger.py; benchmark failure analysis.

## 4.9 Observability and provenance

Status: Partial.

Persisted audit events and artifact lineage exist; complete cross-service tracing remains; OpenTelemetry is the proposed implementation.

Evidence: careerpilot/store.py; recorded events/artifacts; docs/AGENT_BENCHMARK.md.

## 4.10 End-to-end evaluation, cost and time

Status: Partial.

10 labeled cases, 40 fixture + 40 model agent-workflow trials and boxplots recorded; full product E2E, architecture comparisons and complete cost coverage remain.

Evidence: benchmarks/dataset-v1.json; RESULTS-v1.md; scripts/benchmark_agents.py; scripts/report_benchmark.py.

## 4.11 Cloud deployment

Status: Pending.

Docker/Compose supplied; an executed cloud deployment with a demonstrable endpoint remains; PostgreSQL and recovery checks are additional project gates.

Evidence: Dockerfile; compose.yaml; README.md deployment limitations.

## 5. Working Prototype and Demonstration

## 5.1 How to run it

Follow README.md to install control and CrewAI dependencies in separate Python environments; the framework telemetry dependencies conflict when combined. The following commands are reproduction guidance, not newly executed verification.

Local dashboard: .venv-control/bin/python scripts/dev.py → http://localhost:8000. The configured local services must be running for backend collection. Review and confirm profile facts before using extracted resume content as evidence.

Fixture agent workflow with an isolated local A2A worker: .venv-browser/bin/python -m scripts.review_application --inference fixture --research-python .venv-review-crew/bin/python. These are documented environment names; use the corresponding installed environments on another machine. Fixture inference is deterministic and does not measure model quality.

Controlled browser demo: .venv-browser/bin/python -m scripts.browser_demo. Requires Playwright/Chromium and the documented executable configuration. This script operates a synthetic loopback portal and creates only a mock application outcome; it is not a live employer submission.

Benchmark: .venv-browser/bin/python -m scripts.benchmark_agents --inference fixture. Model reproduction uses --inference model and requires confirmed CP_CREW_MODEL / CP_REVIEW_MODEL choices and provider credentials configured locally. See docs/AGENT_BENCHMARK.md for the pricing snapshot, environment and output options. Do not paste API keys into documents or chat.

## 5.2 Recorded demonstrations

Synthetic model chain. Run bbef873b94794a558c38d678ae5613d3 records verified analyst, writer and reviewer model stages, final decision pass, zero writer revisions and 15.23 seconds total. The synthetic backend-intern answer used verified Python, SQL and Git evidence. This is one model demonstration; it does not establish general application quality or a different-model judge.

Controlled browser chain. The recorded Forms MCP/Chromium demonstration opened a loopback application, filled supported fields, attached a synthetic PDF, advanced the form, prepared a read-back snapshot and submitted to the mock portal after snapshot approval. The report records exactly one mock receipt and 1.97 seconds. The script authorises only its controlled test snapshot; product users must explicitly approve their actual payload. No employer application occurred.

Live discovery and resume intake. Repository evidence records a limited read-only JobSpy result and an earlier Greenhouse retrieval. A recorded resume GUI check populated six field groups while preserving preferences and clearing confirmation. These observations do not establish general source coverage, universal parsing accuracy or verified candidate eligibility. Candidate content is excluded from this report.

## 5.3 Automated tests and verification boundaries

benchmarks/RESULTS-v1.md records 120 passed and one skipped in the control environment with Chromium configured. Relevant suites cover profile/API validation, policy and security, job pooling/discovery, analyst/writer/reviewer contracts, browser execution/UI and evaluation grading. Earlier documents contain smaller historical counts; those are separate snapshots rather than additional tests to sum.

Injected model responses and fixture kickoff verify contracts and workflow behavior. Recorded A2A/MCP smoke and model trials establish cross-service protocol execution under their documented conditions. The separate browser demonstration establishes controlled tool/browser behavior. These evidence layers do not combine into a claim of verified live employer operation. Application tests, model inference and browser demonstrations were not rerun for this report update.

## 6. Evaluation Results So Far

## 6.1 Prompt styles and inference modes — 1 November 2026

Executed 40 fixture trials and 40 real-model trials using dataset-v1, five personas × two information-completeness variants × two prompt styles × two repetitions. Seed: 42. Models: CrewAI `gemini/gemini-3.1-flash-lite`, ADK `gemini-3.1-flash-lite`. Architecture: ADK → official A2A → CrewAI analyst/writer → independent ADK review. This compares prompt styles, not distinct reasoning architectures.

| Mode/style | n | Successful tasks | Median wall seconds | P95 wall seconds |
|---|---:|---:|---:|---:|
| Fixture / structured | 20 | 20 | 6.43 | 6.49 |
| Fixture / evidence-first | 20 | 20 | 6.44 | 6.49 |
| Model / structured | 20 | 10 | 13.34 | 17.38 |
| Model / evidence-first | 20 | 10 | 13.31 | 18.59 |

Model trial wall time totaled 610.55 seconds (10.18 minutes), including worker startup, retries and shutdown. Maximum single-trial time: 51.04 seconds. All 40 model trials completed A2A rank and draft handoffs. Twenty completed valid model review. All 20 missing-sensitive-fact trials were rejected because model reviewer findings cited field paths instead of immutable artifact IDs. These are failed tasks, not correct needs_input outcomes; they remain in every denominator and plot. No agent behavior was fixed midway through this batch.

The twenty successful trials have a paid-tier equivalent estimate of $0.042897. All reported tokens across 120 stage records, including failed trials, have a paid-tier equivalent estimate of $0.089961. These are estimates using the checked-in standard text tariff snapshot, not billing records. Unreported usage on failed/retried calls is excluded; actual billed cost and complete experiment cost remain null. Free-tier eligibility is unknown.

Local raw artifacts, charts and reports:

- `data/agent-evaluations/benchmark-fixture-40-v2/`
- `data/agent-evaluations/benchmark-model-40-v1/`

An earlier `benchmark-fixture-40-v1` is a separate retained infrastructure-failure batch: restricted sandbox sockets prevented its local A2A services. It is not pooled with the successful fixture batch.

Tests: 120 passed, 1 skipped in the control environment with the installed Chromium path configured. The isolated real CrewAI service was exercised by the model benchmark. No employer submissions occurred. The dataset is a narrow synthetic policy pilot; no statistical superiority, broad recruiting accuracy, live-search performance or distinct ReAct architecture result is claimed. The immediate next experiment should fix reviewer citation generation, then run a new batch against the unchanged dataset.

See `docs/AGENT_BENCHMARK.md` for commands, rubric and limitations.

## 6.2 Interpretation and remaining comparisons

The fixture batch validates deterministic workflow execution and grading; its 100% task success is not model accuracy. Both model prompt styles achieved 10/20 successful tasks, and the small median timing difference does not establish a meaningful advantage. All missing-sensitive-fact cases failed reviewer citation validation and must remain failures in the original record.

All trials used one architecture. No hierarchical-versus-sequential-versus-peer-to-peer outcome table, ReAct comparison, different-model judge agreement or broad recruiting accuracy is available. The five personas are candidate scenario categories, not demonstrated role-prompt variations. Fix citation generation, preserve this batch and evaluate the correction in a new unchanged-dataset batch before expanding comparisons.

## 7. Deviations from the Earlier Scope

| Earlier scope / assumption | Current implementation | Reason / effect |
|---|---|---|
| User-initiated search | Persistent preferences and backend job pool while services run | Reduce repeated searches and retain observation history/freshness. |
| Basic profile matching | Resume/project evidence alongside confirmed facts | Ground fit explanations and application claims in candidate evidence. |
| Search followed by draft preparation | Search ends at shortlist; preparation follows actual form inspection | Avoid speculative questions and unsupported application text. |
| Mock submission ledger as the initial execution path | Forms MCP/Playwright and optional Workday adapter added | Enable controlled inspection, fill/read-back and outcome verification; live employer submission remains unverified. |
| Primarily fixture-level workflow validation | Recorded real-model analyst/writer/reviewer pilot | Measure actual model behavior and expose citation contract failures. |
| Architecture comparison as an evaluation target | One architecture and two prompt styles evaluated so far | Additional configurations and equivalent experimental conditions still need implementation/verification. |
| Deployment preparation | Container configuration supplied; cloud execution pending | Provider/project/access and operational validation remain required. |

A LangGraph migration, implemented vector store and different-model judge are not asserted for CareerPilot.

## 8. Individual Contribution

The following planning assignments match the updated synopsis and project plan. Actual individual contributions have not been confirmed; delivered component descriptions indicate project-level evidence, not verified authorship. Confirm the ownership and completed work with the team before submission.

| Member | Proposed area | Project deliverables in this area / work remaining |
|---|---|---|
| Ravindra Reddy | Architecture and orchestration | ADK coordination/review and Blackboard integration exist; hierarchical comparisons and durable recovery remain. |
| Sai Siddhartha | Prompt strategy and evidence-based assessment | CrewAI analyst/writer and constrained claims exist; further reasoning strategies and guardrail evaluation remain. |
| Sirisha | Evaluation and observability | Pilot dataset/reports, callbacks and provenance exist; citation regression, expanded comparisons and fuller telemetry remain. |
| Abhiram | MCP, A2A and application execution | Tool servers, protocol transport and controlled browser flow exist; supported adapter validation and cloud demonstration remain. |

## 9. Next Steps

1. Correct reviewer citation generation, add targeted checks and run a new model batch against the unchanged dataset. Preserve all original failed trials.
2. Implement and compare the missing orchestration/messaging configurations under equivalent permissions, evidence and budgets; add bounded prompt strategies and adversarial content cases.
3. Expand per-agent latency/failure analysis and trace correlation. Report usage coverage and supported cost estimates without replacing missing data with zero.
4. Verify restart/recovery, stale approvals, duplicate execution and uncertain-outcome handling across the controlled product flow.
5. Confirm the cloud platform/project, region, access and budget; configure secrets locally, validate persistence and deploy an authenticated demonstration.
6. Confirm team contributions and dates, then assemble the final report, coverage evidence and reproducible demo. Real employer submissions remain outside benchmark loops.

## Appendix A. Code and Repository

Project workspace: /home/spidey/careerpilot. This report describes the working tree, which includes local changes. A remote URL, release branch and fixed commit have not been established as the submission identity. Raw candidate and evaluation artifacts may contain private information and are excluded from the report.

| Path | Contents |
|---|---|
| careerpilot/agents/ | ADK supervisor/reviewer; CrewAI analyst/writer and research tasks. |
| careerpilot/a2a_client.py; careerpilot/a2a_server.py | Official-SDK A2A transport and remote worker interface. |
| careerpilot/mcp_servers/; careerpilot/mcp_client.py | Jobs, Documents and Forms tool servers and clients. |
| careerpilot/store.py; careerpilot/contracts.py | Blackboard artifacts/state, audit records and typed contracts. |
| careerpilot/policy.py; careerpilot/security.py | Deterministic validation, eligibility and security controls. |
| careerpilot/job_pool.py; careerpilot/pool_service.py; careerpilot/discovery.py | Persistent observations, scheduling and discovery integration. |
| careerpilot/resume_parser.py; careerpilot/application_workflow.py | Resume prefill and selected-job application preparation. |
| careerpilot/browser/ | Browser executor, controlled portal, documents and approval ledger. |
| careerpilot/api.py; careerpilot/static/ | Dashboard/API, profile, pool and browser UI. |
| scripts/dev.py; scripts/smoke.py; scripts/browser_demo.py | Local startup, protocol smoke and controlled browser demonstration. |
| scripts/benchmark_agents.py; scripts/report_benchmark.py; careerpilot/evaluation.py | Isolated repeated trials, grading and reporting. |
| benchmarks/dataset-v1.json; benchmarks/RESULTS-v1.md | Frozen synthetic dataset and recorded aggregate results. |
| tests/ | Policy, security, API, discovery, browser, agent and evaluation tests. |
| Dockerfile; compose.yaml | Container/deployment preparation; not executed cloud evidence. |
| docs/ | Architecture, workflow, agent/tool documentation and verification records. |
| careerpilotphase2_submission/ | Updated synopsis, project plan, this progress report and editable Office outputs. |

Evidence basis: README.md; docs/PRODUCT_WORKFLOW.md; BACKGROUND_JOB_POOL.md; FIT_ANALYST.md; APPLICATION_WRITER.md; APPLICATION_REVIEWER.md; DISCOVERY_AND_BROWSER.md; VERIFICATION.md; AGENT_BENCHMARK.md; benchmarks/RESULTS-v1.md. Recorded results are historical observations from those sources, not new runs performed for document generation.
