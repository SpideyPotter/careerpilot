# CareerPilot

Autonomous Multi-Agent Career Assistance and Job Application System

Updated Project Synopsis (revision 2, Phase 2 review) — Agentic AI Course

Updated: 2 November 2026

| Name | Reg. No. | Section |
|---|---|---|
| Ravindra Reddy | 230480 | CSE 3 |
| Sai Siddhartha | 230634 | CSE 3 |
| Sirisha | 230643 | CSE 3 |
| Abhiram | 230633 | CSE 3 |

## Revision Summary

CareerPilot retains the goal of reducing repetitive job-search and application work through specialised agents, shared evidence and human oversight. This revision describes the current implementation and the remaining course evaluation targets. The table summarises design refinements; it does not assert an undocumented Phase 1 framework or model choice.

| Area | Earlier proposal / scope | Revised design and current status |
|---|---|---|
| Agent frameworks | Multi-agent career assistance | Google ADK for coordination and independent application review; CrewAI for fit analysis and constrained application writing. No additional agent framework is introduced. |
| Agent communication | Shared candidate and job context | Durable Blackboard artifacts plus authenticated A2A handoffs between the ADK and CrewAI services. |
| Discovery workflow | User-initiated job search | Saved preferences support backend collection, deduplication, freshness tracking and a persistent candidate/job queue while services are running. |
| Application preparation | Matching followed by draft preparation | Search ends with an evidence-based shortlist. Application preparation begins after job selection and actual form inspection; answers address observed questions. |
| Candidate evidence | Resume/profile inputs | PDF extraction, project context and user-confirmed facts; extracted text requires review before use as verified information. |
| Guardrails | Factual and user-control requirements | Typed contracts, evidence references, eligibility handoffs, restricted tools, exact-payload approval, stale-approval rejection and duplicate protection. |
| Monitoring and prompts | Workflow tracing and prompt evaluation | ADK/CrewAI callbacks and artifact provenance; structured and evidence-first prompts compared in a recorded pilot. ReAct, reflection and architecture comparisons remain planned. |
| Models | Configurable provider-backed execution | Recorded pilot used Gemini 3.1 Flash Lite through both frameworks; fixture mode remains a separate deterministic baseline. A different-model judge has not been demonstrated. |
| Deployment | Local prototype | SQLite-backed local execution is demonstrated; container configuration is supplied. Executed cloud deployment remains pending. |

## Section 1: Updated Problem Statement

Job seekers repeatedly search multiple job boards, identify duplicate or outdated listings, compare job requirements with their resumes and projects, and enter the same information into employer application forms. This work consumes time and makes it difficult to maintain a consistent, factual application history. Important requirements, such as experience, location or work authorisation, may be missing or ambiguous.

A single-prompt assistant can suggest jobs or write an application answer, but it may invent qualifications, overlook an eligibility constraint or produce text without evidence. Reliable assistance requires a workflow that separates discovery, assessment, answer preparation, review and submission, with a record of the information used at each stage.

CareerPilot addresses this problem with a multi-agent career assistant. The candidate uploads a resume, confirms extracted facts, adds project evidence and saves preferences. Backend services maintain job observations and produce an explained shortlist. For a selected eligible job, the system inspects the actual application form, fills supported fields from verified facts and requests missing information. An independent review checks prepared answers. Submission requires explicit approval of the actual read-back payload, and the system records a receipt or an uncertain outcome. Arbitrary unattended employer applications are outside the demonstrated scope.

Objectives

1. Maintain a persistent job pool with source history, deduplication, freshness and closure tracking, reducing repeated manual searches.
2. Assess job fit using verified resume and project evidence, deterministic eligibility rules and structured explanations; surface unknown requirements.
3. Demonstrate Google ADK and CrewAI interoperability over A2A, shared Blackboard context and tool execution through multiple MCP servers.
4. Prepare answers only for inspected application questions, review claims against evidence and request missing facts instead of inventing them.
5. Bind human approval to the actual application payload and documents, prevent duplicate or stale-authorised submission, and retain auditable provenance.
6. Compare orchestration and prompting alternatives on labeled scenarios using task success, latency, token usage and supported cost estimates, then validate a cloud deployment.

Research question

How do shared-Blackboard coordination, orchestration patterns and prompt strategies affect job-matching quality, application correctness, recovery, running time and cost in a heterogeneous Google ADK–CrewAI system?

## Section 2: Methodology (revised)

Architecture — Multi-Agent System across two frameworks

The Google ADK supervisor coordinates candidate validation, discovery, artifact creation and delegation. A separate CrewAI service runs a Fit Analyst and an Application Writer. An ADK Application Reviewer checks generated outputs against the candidate, job, observed questions and evidence. The reviewer may request one writer revision; unresolved findings or missing facts stop preparation and require further input. The supervisor is a deterministic ADK workflow agent rather than a demonstrated autonomous LLM planner.

Figure 1. Logical architecture: Candidate/dashboard → ADK supervisor → Jobs and Documents MCP → shared Blackboard → A2A → CrewAI Fit Analyst / Application Writer → ADK review → human approval → controlled Forms MCP/browser execution → receipt or uncertain outcome. The writer and browser stages occur after job selection and form inspection.

Sequential and parallel discovery are implemented. A hierarchical planning comparison and an alternative direct-message / peer-to-peer configuration remain evaluation targets. The current benchmark uses one agent architecture and must not be presented as evidence that one architecture outperforms another.

Messaging — Blackboard + MCP + A2A

Blackboard (state). SQLite-backed storage preserves immutable, hash-checked candidate, job, evidence, assessment, answer and review artifacts, together with application state and audit events. Agents exchange artifact references rather than repeatedly copying full documents. This supports provenance from source information through assessment, review, approval and receipt. SQLite is tested; the supplied PostgreSQL configuration still requires integration verification.

MCP (tools). Separate Jobs and Documents MCP servers expose job discovery, profile validation and PDF extraction. Forms MCP supports controlled browser inspection, filling, read-back and submission operations. The browser path uses Playwright, with an optional Workday adapter. Unsupported controls, login barriers and unknown requirements cause handoff. A controlled browser demonstration does not establish successful operation across live employer sites.

A2A (agents across frameworks). The ADK service delegates to the remote CrewAI service through the official A2A SDK transport, carrying run-scoped Blackboard references. CrewAI reads the referenced artifacts, executes its task, persists outputs and returns references. Authentication, typed validation and immutable reference checks constrain cross-service exchanges.

Communication sequence for one application cycle

1. Candidate → Documents MCP / ADK: upload a PDF, review extracted information, confirm profile facts and save job preferences.
2. ADK → Jobs MCP → Blackboard: collect job observations, deduplicate listings and retain source/freshness information.
3. ADK → CrewAI Fit Analyst (A2A): dispatch profile, resume/project evidence and job references for assessment.
4. Fit Analyst → Blackboard → ADK: return structured eligibility decisions, fit explanations and evidence references; publish a shortlist.
5. Candidate → ADK / Forms MCP: select an eligible job and inspect its actual application form. Missing eligibility information causes handoff.
6. ADK → CrewAI Application Writer (A2A), when an observed question needs generated text: prepare a constrained answer from verified claims. Unknown required facts produce a request for input.
7. ADK Reviewer → Blackboard: check answers and evidence, allow at most one writer revision, then pass, stop or request missing input.
8. Forms MCP / candidate: fill supported fields, read back actual values and review payload/document bindings. Only explicit approval authorises submission; retain a receipt or an uncertain outcome.

Prompt strategy, evidence grounding and model selection

Fit assessment uses candidate skills, experience, education, projects, verified resume facts and job requirements. Application writing uses a constrained claim catalog and the actual question schema. The reviewer validates evidence references and unsupported claims. The present grounding approach uses persisted artifacts; a vector database or retrieval-augmented generation pipeline is not claimed as implemented.

The recorded pilot compares structured and evidence-first prompts with the same architecture, models and tools. Evidence-first prompts add an evidence/constraint checklist; they do not implement a ReAct tool-action loop. Five candidate personas represent backend, frontend, data, mobile and platform profiles. These are scenario categories rather than demonstrated agent-role prompt personas. Bounded ReAct, reflection and role-persona comparisons remain planned experiments.

Fixture mode exercises the framework and protocol path with deterministic outputs. Model mode uses configured provider-backed inference. The recorded model pilot used CrewAI gemini/gemini-3.1-flash-lite and ADK gemini-3.1-flash-lite. The reviewer is a separate agent but used the same underlying model family/version; it is not a different-model judge. Any future independent judge and alternative model choices must be explicitly configured and evaluated. Credentials remain in local environment or secret configuration, never in reports or committed files.

Guardrails, monitoring and observability

Guardrails include Pydantic validation, immutable artifact checks, scoped references, eligibility constraints, evidence-backed answer contracts, injection-related controls and restricted tool operations. Unknown sensitive facts require user input. Model review cannot authorise submission. Browser approval is bound to read-back values and document hashes; changes invalidate approval. Duplicate prevention, submission controls and uncertain-outcome handling reduce repeated or ambiguous actions. These measures do not establish comprehensive protection against all adversarial inputs.

Callbacks record agent/task activity, tool and protocol timing, errors and intermediate artifact references. The dashboard exposes activity, latency information and provenance. Evaluation bundles preserve frozen inputs, configuration, structured outputs, artifacts, events and reported usage. Audit records provide application-level traceability; distributed tracing and complete cost telemetry remain unfinished.

Evaluation and deployment

The recorded pilot uses ten synthetic labeled cases: five candidate personas, each with complete information and a missing-sensitive-fact variant. Two prompt styles and two repetitions produce 40 trials per inference mode. Grading labels are withheld from agents. The evaluation checks final decisions, eligibility results, revision limits and the absence of approval/submission artifacts. Failures remain in denominators and timing plots.

The 1 November 2026 results record 40/40 successful fixture trials and 20/40 successful model tasks. Both model prompt styles achieved 10/20 task success. All twenty missing-sensitive-fact trials failed reviewer citation validation because findings cited field paths instead of immutable artifact IDs. These are failed tasks, not successful requests for input. Median model trial wall time was 13.34 seconds for structured prompts and 13.31 seconds for evidence-first prompts. These results do not establish superiority between prompt styles.

Reported stage tokens across the model batch yield a paid-tier equivalent estimate of USD 0.089961 using the recorded tariff snapshot. Missing usage from failed/retried calls prevents a complete experiment-cost claim; actual billing is unknown. This is an agent-workflow pilot using synthetic inputs, excluding live discovery, GUI latency and employer submission. It is not a full product or live-employer benchmark.

Next evaluation work includes correcting citation generation, running a new unchanged-dataset batch, expanding labeled cases, comparing orchestration and prompting configurations, and reporting per-agent latency, failures, token coverage, cost estimates and boxplots. The deployment target is an authenticated cloud-hosted container setup; platform selection and an executed cloud demonstration remain pending. Existing Docker/Compose configuration alone is not a deployed system.

## Section 3: Project Plan and Division of Work

The accompanying Updated Project Plan contains the detailed timeline and progress against plan. The remaining milestones are reviewer citation correction and re-evaluation; architecture/prompt comparisons; fuller telemetry and recovery validation; and an authenticated cloud demonstration. Real employer execution requires separate verification beyond the controlled browser tests.

The assignments below are proposed for planning and require team confirmation. They do not assert individual authorship or completed contributions.

| Member | Proposed primary ownership | Proposed key deliverables |
|---|---|---|
| Ravindra Reddy | Architecture and orchestration | ADK supervisor and review coordination; workflow recovery; sequential/parallel and hierarchical comparison; Blackboard integration. |
| Sai Siddhartha | Prompt strategy and evidence-based assessment | CrewAI Fit Analyst and Application Writer; resume/project grounding; structured/evidence-first prompts and planned reasoning variants; answer guardrails. |
| Sirisha | Evaluation and observability | Labeled scenarios and grading; reviewer citation regression checks; callbacks and provenance; latency/token/cost reports and comparison plots. |
| Abhiram | MCP, A2A and application execution | Jobs/Documents/Forms MCP integration; authenticated A2A handoffs; browser read-back and approval controls; deployment preparation and protocol verification. |

Evidence and verification note

This synopsis is based on repository documentation, including PRODUCT_WORKFLOW, BACKGROUND_JOB_POOL, APPLICATION_REVIEWER, DISCOVERY_AND_BROWSER, AGENT_BENCHMARK and benchmarks/RESULTS-v1.md. Recorded historical test and model results are distinguished from proposed work. Creating this report does not rerun application tests, live inference, cloud deployment or employer submission.
