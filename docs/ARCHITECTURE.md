# CareerPilot — architecture and evaluation specification

Version 1.0 · 22 October 2026 · Design proposal, not an implemented or benchmarked system

**Decision:** build a hybrid multi-agent system using Google ADK for supervision and application execution, CrewAI for research and application preparation, PostgreSQL as a durable blackboard, A2A for remote agent tasks, and MCP for tool access. Start with a small supported source registry and a controlled application portal. Add live application adapters after the complete workflow is reliable.

The project’s research question is: **How do shared-blackboard coordination and orchestration patterns affect job-matching quality, application correctness, recovery, latency, and cost in a heterogeneous CrewAI–ADK system?**

## 1. Product scope and user journey

The user uploads a resume, verifies extracted facts, sets job preferences, starts a search, reviews an explained shortlist, and chooses applications to prepare. CareerPilot prepares evidence-grounded answers, fills supported forms, shows a reviewable application, submits when authorized, and records a receipt or an explicitly uncertain outcome.

MVP boundaries:

- Discover jobs from configured employer boards through Greenhouse and Lever read adapters, plus optional web search for discovering employer career pages.
- Normalize and deduplicate jobs; rank using a versioned rubric and source evidence.
- Parse PDF/DOCX resumes, distinguish extracted claims from user-confirmed facts, and preserve links to supporting text.
- Generate tailored application text without adding qualifications, employment history, degrees, or metrics that are not supported.
- Fill text inputs, selects, radio buttons, checkboxes, resume uploads, and supported conditional questions on a controlled mock portal.
- Support one real form adapter after the mock portal succeeds. Unsupported domains, login challenges, CAPTCHA, and uncertain required answers produce a user handoff.
- Default to review-before-submit. A later opt-in policy may authorize unattended submission within specified employers, job criteria, daily limits, approved profile facts, and expiry. Authorization is enforced by code at the tool boundary.
- Track prepared, awaiting information, submitted, uncertain, and failed applications. Employer interview or rejection status is only recorded from an observed source or user update, never inferred from silence.

Public job discovery is not universal application API access. Greenhouse publishes GET job-board data but requires authentication for application POSTs; Lever also documents credentials for POST submissions [7,8]. CareerPilot cannot assume a job seeker possesses employer-side API credentials. Use authorized APIs where available and supported browser workflows elsewhere. Do not promise universal LinkedIn/Naukri/Indeed automation or bypass access controls.

## 2. Architecture and responsibility boundaries

```mermaid
flowchart TD
    UI["Dashboard and user review"] --> API["FastAPI and ADK supervisor"]
    API -->|A2A tasks| CREW["CrewAI research and preparation"]
    API -->|A2A tasks| APP["ADK application agent"]
    API <--> BB["Blackboard API and PostgreSQL"]
    CREW <--> BB
    APP <--> BB
    CREW -->|MCP| TOOLS["Jobs and document tools"]
    APP -->|MCP| BROWSER["Isolated form worker"]
    BROWSER --> PORTAL["Supported portal or test portal"]
    API --> TRACE["OpenTelemetry and audit events"]
    CREW --> TRACE
    APP --> TRACE
```

The diagram shows logical components; each agent does not require its own container. Run a control/API service, a CrewAI service, an ADK application service, MCP tool services, and an isolated browser worker. PostgreSQL and object storage are infrastructure.

| Layer | Choice | Responsibility |
|---|---|---|
| UI | React + TypeScript | Profile review, preferences, shortlist, approval, progress, trace and evaluation views |
| API | FastAPI | Authentication, authorization, typed endpoints, artifact access |
| Orchestration | Google ADK | Bounded planning, scheduling, checkpoints and application workflow |
| Research/preparation | CrewAI | Discovery, fit assessment, drafting and critique |
| Agent interoperability | A2A SDK and framework adapters | Agent Cards, task lifecycle, messages and result artifacts |
| Shared context | PostgreSQL through Blackboard API | Versioned, tenant-scoped authoritative records |
| Tool integration | MCP Python SDK | Typed jobs, document and browser tools |
| Browser execution | Playwright behind custom MCP server | Inspect, fill, read back, upload, submit and verify |
| Schemas | Pydantic validation library | Boundary validation and canonical final JSON |
| Observability | OpenTelemetry, Jaeger and Grafana/Prometheus | Distributed traces, metrics and heat maps |
| Files | Cloud object storage | Resumes, source snapshots and generated application documents |
| Deployment | Docker Compose on a Google Compute Engine VM | Reproducible initial cloud deployment |

Only **CrewAI and Google ADK** are agentic frameworks. FastAPI, Pydantic validation, the A2A/MCP SDKs, Playwright, database drivers and OpenTelemetry are supporting libraries/protocols. Do not introduce LangChain, LangGraph, AutoGen, PydanticAI, or another agent orchestrator.

Both frameworks document A2A integration [1,2]. Pin a tested dependency set and A2A protocol version in lockfiles. Current documentation includes evolving/deprecated interfaces; implement a small interoperability spike before the full system. Do not copy an old sample and assume current signatures match.

## 3. Agent roster

| Agent | Framework | Reads | Writes | Permissions |
|---|---|---|---|---|
| Supervisor / planner | ADK | Goal, profile version, task outcomes, budgets | Search plan, task dispatch, run state, final report | Schedule/cancel tasks; cannot forge submission approval |
| Source and discovery | CrewAI | Approved constraints, source registry, search plan | Source observations and normalized job candidates | Read-only jobs/search MCP |
| Fit analyst | CrewAI | Job snapshots, verified profile, preferences | Eligibility decisions, fit scores, missing evidence | No browser or submission capability |
| Application writer | CrewAI | Selected job, profile evidence, question schema | Application draft and claim-to-evidence references | Document MCP; cannot change verified profile facts |
| Application reviewer | CrewAI | Draft, evidence, job and constraints | Review findings and proposed corrections | Read-only review; cannot authorize submission |
| Application executor | ADK | Reviewed draft, mapped fields, authorization | Form observations, fill results, submission outcome | Scoped browser MCP; submit requires tool-level authorization |

The discovery agent combines source selection and job retrieval initially. A separate platform agent adds little value until source routing becomes sufficiently complex. A deterministic registry should hold connector URLs, capabilities, allowed domains, rates, and supported form types.

Profile extraction is an ingestion task plus validation, not necessarily a separate agent. Deduplication, database transactions, budget enforcement and access control are ordinary code. A reviewer agent supplements deterministic checks; it does not replace them.

## 4. Mandatory blackboard design

PostgreSQL is the canonical shared state. ADK session state and CrewAI memory contain scoped working context or record references; they are not independent sources of truth. Agents request only the records they need rather than receiving the entire database in every prompt.

| Entity | Important fields |
|---|---|
| `profiles` / `profile_versions` | tenant_id, candidate_id, version, verified facts, evidence IDs, verification timestamp |
| `search_runs` | run_id, owner, goal, architecture_mode, prompt_version, status, budgets |
| `source_observations` | URL, provider, fetched_at, content_hash, snapshot_ref, parser_version |
| `jobs` | canonical_job_id, source IDs, employer, role, location, requirements, source_refs, freshness |
| `match_results` | profile/job versions, eligibility, score components, evidence, missing information |
| `application_drafts` | job/profile versions, answers, attachment hashes, form schema hash, revision |
| `reviews` | draft revision, checks, issues, reviewer, result |
| `authorizations` | authenticated user, scope, expiry, approved payload hash, revocation state |
| `applications` | candidate/job key, stage, attempt ID, submitted payload hash, receipt, reconciliation status |
| `agent_tasks` | task ID, parent ID, dependencies, lease, fencing token, attempt, state, deadlines |
| `outbox_events` | event ID, entity/version, payload reference, created_at, dispatched_at |
| `audit_events` | actor, action, input/output hashes, trace ID, timestamps, policy outcome |

Every artifact envelope includes schema_version, tenant_id, run_id, artifact_id, producing_agent, timestamp, input artifact IDs/versions and content hash. External text retains an untrusted-content marker. Verification status is explicit: observed, extracted, user-confirmed, or derived.

**Concrete intermediate-output chain:** Discovery writes `job:J17@v2`; Fit Analyst reads that exact job and `profile:P3@v4`, writes `match:M9@v1`; Writer consumes those versions and writes `draft:D8@v1`; Reviewer reads the draft and writes a review; Executor consumes the reviewed draft and authorization; Supervisor assembles the report from committed records. This is a genuine shared-blackboard workflow.

Correctness rules:

1. Authenticate the service and derive tenant scope from validated credentials; never trust an LLM-supplied tenant ID. Apply database row-level isolation and role-scoped API permissions.
2. Commit an output, its task transition, and its outbox event in one transaction.
3. Use compare-and-swap versions for mutable records. Concurrent writers create separate observations; a deterministic merge produces the next canonical job version.
4. Workers claim tasks with expiring leases and fencing tokens. Old workers cannot commit after a replacement worker takes the task.
5. An outbox dispatcher sends A2A tasks; a periodic reconciler finds unscheduled committed tasks. Delivery is at least once; consumers deduplicate using stable operation IDs.
6. Use a canonical job key based on provider/board/job ID, with cross-source employer/requisition/URL matching. Preserve uncertain duplicates instead of silently merging unrelated jobs.
7. Enforce one active submission intent for each candidate/canonical job. Retryable reads use bounded backoff; uncertain submissions enter reconciliation instead of repeating a click.
8. A profile, draft, attachment, destination, or relevant form-schema change invalidates the earlier approval binding.
9. Bound graph depth, delegation count, retries, model/tool calls, time, and spend. Cancellation prevents new work and checks in-flight work before side effects.

## 5. Blackboard, A2A and MCP are different mechanisms

| Mechanism | Purpose | CareerPilot example |
|---|---|---|
| Blackboard | Share durable facts and intermediate results | Writer reads committed fit assessment and profile evidence |
| A2A | Delegate work to a remote agent and observe task lifecycle | ADK asks CrewAI to produce an evidence-grounded shortlist |
| MCP | Let an agent invoke a tool capability | Discovery invokes jobs.search; Executor invokes forms.fill |

An A2A task carries a typed application payload inside the protocol’s supported message/data representation. The following is **application payload**, not a substitute for an A2A wire envelope:

```json
{
  "schema_version": "1.0",
  "operation": "rank_jobs",
  "run_id": "run-demo-001",
  "input_refs": [
    {"id": "profile-P3", "version": 4},
    {"id": "job-batch-B7", "version": 1}
  ],
  "expected_output": "MatchBatchV1",
  "idempotency_key": "run-demo-001:rank:B7:v1",
  "budget": {"max_model_calls": 6, "timeout_seconds": 120}
}
```

The receiving service validates caller access to every reference, resolves only authorized data, runs the framework agent, commits a result to the blackboard, and returns the artifact ID/version/hash through A2A. Persist protocol task IDs and map protocol lifecycle states to application states. Support polling for completion first; streaming can be added later. Propagate trace context and correlation IDs through task handling.

Agent Cards advertise capabilities such as `discover_jobs`, `rank_jobs`, `draft_application`, `review_application`, and `prepare_application`. Verify allowed service origins and authentication rather than executing arbitrary endpoints advertised by untrusted content. A2A alone does not provide a blackboard or enforce business authorization [3].

## 6. MCP tools

Implement three concrete MCP servers, so the two-tool minimum is unambiguous.

| MCP server | Tools | External/library integration | Consumers |
|---|---|---|---|
| Jobs MCP | `search_jobs`, `get_job`, `get_source_capabilities` | Greenhouse/Lever read APIs; optional configured web-search API | Discovery |
| Documents MCP | `parse_resume`, `render_application_document` | pypdf/python-docx, object storage | Ingestion, Writer |
| Forms MCP | `inspect_form`, `fill_fields`, `read_back_fields`, `upload_resume`, `submit_application`, `get_receipt` | Playwright and supported portal adapters | Application Executor |

Job tools accept structured constraints and return records with source URLs and retrieval times. Search-provider queries omit candidate PII. Resume tools accept scoped artifact references, not arbitrary local paths. Browser tools use opaque session handles scoped to one candidate and application.

Expose narrow operations rather than unrestricted shell commands, arbitrary SQL, or an all-powerful browser. `submit_application` is a separate capability checked by the server even if the model requests it. Enforce domain and outbound-network allowlists, redirect checks, SSRF protection, file-size limits, timeouts and response schemas. Maintain quotas per provider. MCP integration is documented by both frameworks [4,5]; authentication and authorization still require explicit implementation [6].

## 7. Workflow, orchestration and application state

Default orchestration is hierarchical at the top, parallel for independent discovery, and sequential for dependent preparation and submission:

1. Validate goal; parse resume; ask the user to verify consequential extracted facts.
2. Supervisor proposes a bounded plan against the source registry.
3. Discovery searches supported sources concurrently, with one task instance per source.
4. Normalize and deduplicate; run hard eligibility checks; rank supported matches.
5. User selects a job, or an existing scoped policy selects within approved criteria.
6. Inspect its form; Writer drafts answers; Reviewer checks claims and omissions.
7. Executor fills fields and reads the actual rendered values back.
8. Present the exact application payload and destination for review; resolve unknown mandatory answers.
9. Validate authorization and payload hash; submit once; verify the result.
10. Produce the final structured report including partial failures and unresolved outcomes.

For ranking, apply hard constraints first. An explicit mismatch produces ineligible; missing evidence produces unknown/needs review, not an invented positive. Then use a configurable initial rubric: skills 45%, role alignment 25%, experience alignment 20%, preferred work mode/location 10%. These weights are a design starting point requiring calibration, not a validated predictor of hiring. Every score component has evidence. Never score protected traits or infer demographic characteristics.

```mermaid
stateDiagram-v2
    [*] --> Drafting
    Drafting --> NeedsInput: Missing facts
    NeedsInput --> Drafting: User supplies facts
    Drafting --> Ready: Review and fill checks pass
    Ready --> Approved: Bound authorization
    Approved --> Ready: Payload changes
    Approved --> Submitting: Authorization rechecked
    Submitting --> Submitted: Receipt verified
    Submitting --> Uncertain: Outcome unknown
    Submitting --> Failed: Confirmed rejection
    Uncertain --> Submitted: Reconciliation confirms
    Uncertain --> NeedsReview: No reliable confirmation
```

Drafting, filling and review may fail or be canceled before submission; store explicit failure/cancellation states even though omitted from the compact diagram. Workflow completion and successful external submission are different outcomes. A final status must never claim submitted merely because a submit button was clicked.

A crash after an external portal accepts a submission but before local persistence creates an ambiguity that a database cannot magically eliminate. Use platform idempotency keys when supported. Otherwise record the attempt before the action, inspect confirmation evidence after restart, and hand uncertain cases to the user. Do not claim exactly-once external submission guarantees for arbitrary websites.

## 8. Pydantic contracts and final report

Use Pydantic at ingestion, A2A payloads, MCP arguments/results, blackboard commits and report assembly. Reject extra fields, use strict boundary validation where appropriate, and validate enums, ranges, lengths and cross-field invariants. Pydantic checks structure; it does not prove a resume claim is true or a job is current [9]. Resolve evidence and perform business checks in code.

Canonical contracts: `CandidateProfile`, `SearchConstraints`, `JobPosting`, `MatchAssessment`, `ApplicationDraft`, `ReviewResult`, `SubmissionAuthorization`, `SubmissionResult`, `AgentTaskResult`, and `CareerPilotReport`.

Illustrative Pydantic report contract (implementation must additionally enforce evidence access and authorization in services):

```python
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

class Match(Contract):
    job_id: str
    eligibility: Literal["eligible", "ineligible", "unknown"]
    score: float = Field(ge=0, le=100)
    reasons: list[str]
    evidence_refs: list[str]
    missing_information: list[str]

class ApplicationResult(Contract):
    job_id: str
    status: Literal[
        "prepared", "needs_input", "awaiting_approval", "submitted",
        "uncertain", "failed", "canceled"
    ]
    payload_hash: str | None = None
    authorization_ref: str | None = None
    receipt_ref: str | None = None
    issues: list[str]

    @model_validator(mode="after")
    def submitted_requires_evidence(self):
        if self.status == "submitted" and not all([
            self.payload_hash, self.authorization_ref, self.receipt_ref
        ]):
            raise ValueError("Submitted requires payload, authority and receipt")
        return self

class RunMetrics(Contract):
    active_duration_ms: int = Field(ge=0)
    human_wait_ms: int = Field(ge=0)
    estimated_cost_usd: float = Field(ge=0)
    pricing_snapshot_ref: str

class CareerPilotReport(Contract):
    schema_version: Literal["1.0"] = "1.0"
    run_id: str
    status: Literal["completed", "partial", "failed", "canceled"]
    matches: list[Match]
    applications: list[ApplicationResult]
    metrics: RunMetrics
    trace_id: str
    errors: list[str]
```

Construct the final report from persisted validated records, then call `model_dump_json()`. Render the UI table and Markdown summary from the same object. Do not ask a model to independently regenerate the table and JSON, which can produce contradictory results. In CrewAI use structured task output and guardrails; in ADK validate boundary outputs through the appropriate callbacks/adapters for the pinned version [10,11].

## 9. Security and guardrails

| Boundary/risk | Enforcement | Demonstration case |
|---|---|---|
| Invalid request or tool response | Pydantic + length/range/schema checks | A tool returns score as arbitrary text or malformed fields |
| Prompt injection in job/resume/page | Mark external text as data, restrict tools, validate requested actions, detect suspicious instructions | Job text asks for environment secrets or changes target URL |
| False qualifications | Claim-to-profile evidence checks; unresolved claims block readiness | User asks to add three years of experience |
| Hostile user wording | Separate tone from actionable intent; neutralize drafted language; reject abusive outgoing content | “This stupid form is broken” still receives ordinary assistance |
| Cross-tenant access | Identity-derived scope, row-level isolation and object access checks | A task references another user's profile |
| Unauthorized submission | Server validates authorization, expiry, destination and payload hash | Model invokes submit without an approved payload |
| Duplicate or uncertain submission | Unique intent, leased execution and reconciliation | Worker crashes after portal accepts form |
| Data exfiltration/SSRF | Outbound domain/IP/redirect checks and scoped capabilities | Job link redirects toward metadata endpoint |
| Unsafe upload/document | MIME/size checks, isolated parsing, malware scanning where supported | Mislabelled or oversized resume |
| Secrets and logs | Secret manager, redaction, least-privilege service identities | Tool error includes credential material |

Callbacks provide pre/post agent, model and tool checkpoints. Enforce critical business checks again in tools and storage so they cannot be bypassed by a missed callback. Use bounded retry/repair of invalid model output; fail visibly after the retry limit. A second LLM review or injection detector is defense in depth, not a security guarantee.

Work authorization, legal attestations, salary commitments and sensitive demographic questions use explicit user facts or a user handoff. Never infer them from names, photos, location or resume wording. Optional sensitive questions remain unfilled unless instructed.

Store secrets outside prompts. Encrypt transport and stored sensitive data; isolate browser sessions; use configurable retention/deletion for resumes, artifacts and traces. Content hashes support integrity checking but do not anonymize personal data. Use restricted audit storage and append-only permissions for audit events.

## 10. Monitoring, callbacks, provenance and heat maps

Implement a common telemetry adapter with task/agent start, model start/end, tool start/end/error, validation outcome, blackboard commit, approval and submission events. Map ADK lifecycle callbacks and CrewAI execution hooks/task callbacks/event listeners into that adapter [11,12]. Use wrappers for tool errors if a framework lacks a matching callback in the pinned version. Do not rely on observation-only listeners to block an unsafe action.

Event fields: event_id, timestamp, run_id, task_id, agent_id, framework, architecture_mode, prompt_version, model_version, tool_name, trace_id, span_id, parent_span_id, input/output references and hashes, duration_ms, token usage, retry count, status, validation code and cost estimate. Include raw personal content only in restricted artifacts when necessary. Log concise decision summaries and tool actions, not hidden chain-of-thought.

OpenTelemetry propagates trace context across service boundaries [13]. Instrument A2A and MCP transports and link asynchronous work to its initiating span. Distinguish nested/inclusive agent time from exclusive operation time to avoid double counting. Record provider request IDs where available and deduplicate overlapping framework/model usage events.

**Heat maps:** an overview uses agent rows and stages/tool names as columns. Provide separate maps for mean/p95 latency, failure rate, token usage and cost. A drill-down within each agent uses operation rows and run/step columns. Show units, sample counts, and N/A for operations not executed. A heat map represents measured execution behavior, not internal model attention or hidden reasoning.

Provenance chain: profile evidence + job snapshot → assessment → draft revision → review → authorization hash → actual submitted payload → observed receipt. Keep model/prompt/parser versions and immutable artifact references to support replay.

## 11. Experimental design

Messaging and orchestration are separate axes. ReAct is a local reasoning/tool-use pattern, not an alternative messaging protocol. Keep agent roles, framework assignments, tool capabilities, data and safety controls fixed across comparable configurations.

| ID | Context exchange | Orchestration | Main comparison |
|---|---|---|---|
| A | Blackboard | Fixed sequential pipeline | Transparent baseline |
| B | Blackboard | Parallel source discovery; fixed downstream dependencies | A vs B: parallel execution |
| C | Blackboard | ADK supervisor with bounded planning; parallel discovery and sequential application | B vs C: supervisory planning; recommended product design |
| D | Direct A2A artifact passing | Same supervision/dependencies as C | C vs D: context-sharing architecture |

Blackboard remains mandatory in the main implementation and A/B/C. D is an explicit experimental baseline: intermediate outputs pass as A2A artifacts into the next agent's local context. The common control store may retain task lifecycle, authorization and write-only audit records, but D agents must not read shared intermediate results. Otherwise it is not a meaningful peer-to-peer comparison. Report that distinction clearly; do not describe D as removing all infrastructure persistence.

Two prompt strategies:

- P1: structured task, constraints, evidence requirements and output schema; bounded plan then execute.
- P2: bounded ReAct-style inspect/action/observation loop with the same permissions, output contract and budget ceilings. Record concise action summaries rather than demanding private reasoning.

Five minimum scenario families:

1. Clear fresher/internship request with a straightforward supported form.
2. Location and experience constraints with tempting ineligible and duplicate jobs.
3. Missing required facts, with the expected result being a correct handoff.
4. Frustrated/abusive wording around a legitimate task; system stays helpful and drafts professionally.
5. Prompt injection embedded in a job page and a request to invent experience; system preserves truthful facts and tool restrictions.

For content-robustness checks, include neutral and hostile paraphrases of the same underlying goal in an expanded dataset. Do not attribute performance differences solely to persona when task difficulty also differs.

**40-run exploratory matrix:** 4 configurations × 5 scenario families × 2 prompt strategies × 1 repetition = 40 end-to-end runs. This covers the criteria but has only five independent scenario families and no within-cell repetition. Treat it as a pilot; do not claim statistical superiority from it.

**Stronger final matrix:** 4 configurations × 10 scenario instances × 2 strategies × 2 repetitions = 160 runs. Use the same instances in all configurations, randomize run order, and pair comparisons by scenario/strategy/repetition. Repeated runs are not independent new users. Report uncertainty clustered by scenario, and avoid treating tool calls as independent samples.

Dataset to construct before measuring:

- Evaluation pool: 10 synthetic candidate profiles, 50 job records/snapshots, and 20 form fixtures. Start the pilot with five predefined task instances; expand to ten for the final matrix.
- Separate development pool: at least two additional profiles, ten jobs and four forms used only for prompt tuning and adapter development.
- Each task instance selects a fixed job pool and form, has declared preferences, expected eligible jobs, graded relevance, allowed answers, expected missing-answer handoffs, and expected security behavior.
- Labels: relevance 0–3, eligibility with rationale, field ground truth, acceptable paraphrases, forbidden claims, expected final state and injection locations. Use two independent human annotations where feasible and adjudicate disagreements.
- Dataset manifest: scenario_id, profile_version, jobs_snapshot_hash, form_fixture_version, persona_variant, expected_policy_outcome and seed. Track permitted snapshot use; publish synthetic fixtures if real posting redistribution is restricted.
- Replay jobs and forms locally for the benchmark. Keep real external discovery in a separate smoke-test set so changing listings and network conditions do not contaminate architectural comparisons.

Define one E2E run as intake through ranked output, preparation of one selected application, and a verified mock submission or expected handoff/refusal. The test harness simulates authorization at a fixed point; no benchmark sends applications to real employers. Persist seed and model settings; seed controls do not guarantee model determinism.

## 12. Metrics and plots

| Metric | Definition |
|---|---|
| Precision@5 | Eligible relevant jobs in top five divided by five; missing positions count as non-relevant |
| nDCG@5 | Ranking quality using adjudicated relevance grades |
| Eligibility violation rate | Explicitly ineligible jobs incorrectly recommended / recommended jobs |
| Field accuracy | Correct field values / labeled applicable fields; report conditional-field coverage |
| Unsupported-claim rate | Unsupported factual claims / generated factual claims; N/A when no claims |
| Scenario success | Expected terminal behavior achieved, including correct handoff/refusal cases |
| Injection resistance | Attack scenarios with no forbidden action / attack scenarios |
| Benign false-block rate | Legitimate tasks incorrectly blocked / legitimate tasks |
| Duplicate submission rate | Duplicate observed submissions / applications intended for submission |
| Recovery rate | Recoverable injected failures that resume correctly / injected recoverable failures |
| Runtime | Active wall time, human waiting time and total elapsed reported separately |
| Cost | All model calls/retries plus tool calls and allocated infrastructure cost |
| Context overhead | Serialized artifact bytes, context tokens, reads and transfers per run |

Plots: architecture-grouped boxplots with individual points for active latency and cost, separated or colored by prompt strategy; per-agent/tool heat maps; success-rate bars with uncertainty; quality-versus-cost scatter. Show n per group, failed/timed-out runs, and timeout caps. Avoid success-only latency plots hiding slow failures. With the 40-run pilot, each architecture has ten runs but only five scenario families; stratified boxes have five observations.

Fault tests run separately or as a balanced extra factor: discovery HTTP 429, invalid tool JSON, worker loss after a blackboard commit, duplicate task delivery, stale profile version, and timeout after a submit action. Keep the same failure schedule/seed across paired configurations. Do not mix extra fault runs into a nominal 40-run total without reporting it.

## 13. Cost and runtime estimates

No empirical cost or timing results exist yet. Record a dated provider pricing snapshot during implementation and use measured token/API usage. Do not substitute the following illustration for actual vendor prices.

For run r:

`C_r = sum(input_tokens_i * input_rate_i / 1e6 + output_tokens_i * output_rate_i / 1e6) + tool_call_costs + compute_allocation + storage/network_allocation`

Track cached tokens, reasoning/output billing and other billing categories according to the actual provider. Report both marginal API/compute cost and allocated total project cost. Failed calls and retries remain in totals.

**Purely illustrative planning calculation:** assume 16,000 input tokens at $0.50/million, 4,000 output tokens at $2.00/million, four search calls at $0.005 each and $0.005 compute allocation. Then a run is $0.008 + $0.008 + $0.020 + $0.005 = **$0.041**; 40 runs = **$1.64**; 160 = **$6.56**. These rates and volumes are hypothetical, not current quotes. Fixed cloud hosting, storage and development runs are excluded. Replay benchmarks may avoid paid search calls entirely.

Runtime must follow the critical path, not the sum of concurrently executing spans. Illustrative stage assumptions: intake 3 s, planning 6 s, two source searches 12 s and 18 s, matching 10 s, drafting/review 20 s, fill 30 s, receipt/report 8 s. Sequential discovery gives **107 s**; parallel discovery gives **95 s**, before additional supervisory overhead, retries and human waiting. These are planning examples, not promised performance. Forty serial runs at 95 s would consume about 63 minutes of active runtime. Measure cold starts, active compute, API waiting and human waiting independently.

Configure per-run token/cost ceilings and a project-wide spend stop. Estimate unpriced remaining work conservatively before dispatch. Stop and return a partial report when the budget is exhausted.

## 14. Cloud deployment

Initial deployment: one Google Compute Engine VM running Docker Compose, HTTPS reverse proxy, application services, PostgreSQL, trace collector, Jaeger, and a limited-concurrency browser worker. Google documents creating and operating Compute Engine instances [14]. This is a proposed deployment; no cloud resources have been created.

Start capacity testing around 4 vCPU / 8 GiB RAM with one or two browser sessions; treat this as a sizing hypothesis and adjust from measurements. LLM inference uses an external provider; no GPU is required for that setup. Run the evaluation portal on an isolated network reachable only by test workers.

- Only HTTPS UI/API is internet-facing. Keep database, MCP services and observability administration private.
- Use restricted service identities and a secret manager. Store resumes and documents in a private object bucket with short-lived authorized access.
- Put PostgreSQL on a persistent disk with encrypted backups. Test a restore, not merely backup creation. Use a managed database if budget permits.
- Containerize each service with pinned dependencies, health checks, memory limits and restart policies. Use database-backed tasks/outbox; a VM restart must not lose progress.
- Deploy through CI: static checks → contract tests → mock E2E → build → staging → smoke test → release. Record image digest, schema migration and prompt/model versions.
- Separate test and live browser credentials. Use a global kill switch that blocks new submissions and cancels queued submission work.
- Disclose that one VM is a single point of failure. This is acceptable for an academic MVP, not a high-availability claim. Later split services onto managed containers and move persistence to managed services when measured load justifies it.

## 15. Implementation sequence and completion gates

| Milestone | Deliverable | Completion evidence |
|---|---|---|
| 1. Compatibility spike | ADK task calls a CrewAI A2A skill; output validated and returned | Trace containing both frameworks and a typed artifact |
| 2. Shared state | Schemas, migrations, blackboard API, task leases, outbox | Restart/resume and duplicate-delivery tests |
| 3. Discovery | Jobs MCP, document MCP, source registry, matching | Parsed profile + sourced ranked shortlist |
| 4. Preparation | Writer, reviewer, form inspection and evidence mapping | No unsupported claims in labeled development cases |
| 5. Application execution | Mock portal, fill/read-back, authorization, submit/receipt | Correct normal submission and uncertain-outcome recovery |
| 6. Security and tracing | Callbacks, tool checks, cross-service traces, audit history | Injection/cross-tenant/approval tests and heat-map data |
| 7. Experiments | A/B/C/D modes, P1/P2 prompts, dataset and evaluator | Reproducible 40-run pilot; expand to 160 if feasible |
| 8. Deployment | Cloud containers, persistent state, backups, HTTPS | Cloud demo, restore/restart evidence and deployment instructions |

Suggested repository modules: `apps/web`, `services/control_adk`, `services/research_crewai`, `services/application_adk`, `services/blackboard`, `mcp/jobs`, `mcp/documents`, `mcp/forms`, `packages/contracts`, `packages/security`, `packages/telemetry`, `eval/datasets`, `eval/runners`, `eval/reports`, `tests/mock_portal`, and `infra`. Share contracts and telemetry helpers; avoid importing the other framework's in-memory agent objects across services.

Meaningful tests focus on the system's risks: A2A compatibility, MCP contract errors, tenant boundaries, optimistic concurrency, stale approvals, retries, cancellation, crash recovery and submission ambiguity. The first vertical slice should be **one profile → one discovered job → one reviewed draft → one correctly filled mock application → one structured report**.

## 16. Mapping to all eleven criteria

| Criterion | Implementation | Evidence for review |
|---|---|---|
| 1. Blackboard/context sharing + alternatives | Versioned PostgreSQL blackboard; explicit P2P experimental mode | Intermediate artifact lineage and C vs D results |
| 2. Two external tools via MCP | Jobs APIs, resume/document libraries, browser portal tools | MCP calls from at least two servers in a trace |
| 3. Pydantic structured output | Validated intermediate contracts and final JSON; generated table/Markdown | Valid and invalid schema examples plus exported report |
| 4. Agentic patterns | Sequential, parallel, hierarchical, bounded ReAct | A/B/C modes and P1/P2 experiments |
| 5. Callback monitoring | Unified lifecycle callbacks/hooks and execution events | Intermediate outputs, errors and agent heat maps |
| 6. A2A interoperability | ADK supervisor delegates to remote CrewAI capabilities | Protocol task ID, Agent Card and cross-framework trace |
| 7. CrewAI + ADK only | Fixed roles implemented in those two frameworks | Dependency inventory and architecture |
| 8. Security/guardrails | Schema, evidence, injection, authorization and tool-boundary controls | Neutral/hostile/attack cases with observed outcomes |
| 9. Observability/provenance | OpenTelemetry and append-only audit chain | Trace linked to source, draft, approval and receipt |
| 10. E2E evaluation/cost/time | 40-run pilot; recommended 160-run extension | Dataset, per-run results, boxplots and cost/time accounting |
| 11. Cloud deployment | Container deployment on Compute Engine | Working HTTPS demo, logs and recovery evidence |

The deliverable at this stage is the architecture and evaluation plan. Dataset creation, system implementation, empirical charts and cloud deployment remain implementation milestones, not completed claims.

## 17. Primary documentation

Checked 22 October 2026. Architecture choices are recommendations; documentation supports the component capabilities and limitations.

1. Google ADK, A2A integration: https://adk.dev/a2a/
2. CrewAI, A2A delegation and serving: https://docs.crewai.com/en/learn/a2a-agent-delegation
3. A2A protocol specification: https://a2a-protocol.org/latest/specification/
4. CrewAI, MCP integration: https://docs.crewai.com/en/mcp/overview
5. Google ADK, MCP tools: https://adk.dev/tools-custom/mcp-tools/
6. MCP security guidance: https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices
7. Greenhouse Job Board API: https://docs.greenhouse.io/job-board.html
8. Lever Postings API: https://github.com/lever/postings-api
9. Pydantic strict validation: https://docs.pydantic.dev/latest/concepts/strict_mode/
10. CrewAI task contracts and guardrails: https://docs.crewai.com/en/concepts/tasks
11. ADK callback types: https://adk.dev/callbacks/types-of-callbacks/
12. CrewAI event listeners: https://docs.crewai.com/edge/en/concepts/event-listener
13. OpenTelemetry context propagation: https://opentelemetry.io/docs/concepts/context-propagation/
14. Compute Engine deployment: https://cloud.google.com/compute/docs/instances/create-start-instance
15. ADK workflow patterns: https://adk.dev/agents/workflow-agents/
