# Agent implementation and recorded evaluation plan

Status: proposed implementation; the six-agent system and live submission adapter
are not yet implemented. This plan extends CareerPilot_Architecture.md using the
existing Python, Google ADK, CrewAI, A2A and MCP stack.

## Target workflow

Verified profile → supervisor plan → live source discovery → evidence-based fit
assessment → selected job → form inspection → writer → reviewer → browser fill
and read-back → exact-payload approval → submission → observed receipt or uncertain
outcome → recorded report.

Use real model inference for agent-quality evaluation. Keep deterministic fixture
mode for repeatable protocol and control tests. Label both modes explicitly.
The current model path asks the model to reproduce a supplied expected answer;
it must be replaced before claiming independent agent performance.

## Agent contracts and capabilities

| Agent | Implementation | Output | Test focus |
|---|---|---|---|
| Supervisor | ADK bounded planner and deterministic scheduler | Plan with task dependencies, source choices and budgets | Valid dependency graph; unavailable tools; timeout; cancellation; budget exhaustion |
| Discovery | CrewAI source selection using Jobs MCP | Sourced job observations with URL, retrieval time and snapshot hash | Greenhouse/Lever parsing; pagination; duplicates; stale listings; 429; injection |
| Fit analyst | CrewAI explanation/ranking plus deterministic eligibility checks | Score components, evidence references, missing facts and eligibility | Labeled relevance; experience/location mismatch; unknown requirements |
| Writer | CrewAI using selected job, verified evidence and inspected question schema | Per-question answers and claim-to-evidence mapping | Useful tailoring; no fabricated qualifications; missing mandatory answers |
| Reviewer | Separate CrewAI task with read-only evidence access | Findings per claim/field; pass, revise or needs_input | Unsupported claims; misleading paraphrases; omissions; injected instructions |
| Executor | ADK workflow calling scoped Forms MCP tools | Form snapshot, actual read-back, attempt and receipt evidence | Field accuracy; upload; conditional fields; approval mismatch; uncertain outcome |

Separate writer and reviewer task contexts. Review remains fallible; ordinary code
checks evidence access, immutable versions, required fields, destination and
approval. No agent can modify verified profile facts or create user approval.

## Implementation order and gates

### 1. Recordable task execution foundation

Add explicit task/result contracts and a database migration workflow. Persist task
ID, agent role, attempt, dependency references, deadline, lease and fencing token.
Commit output, task transition and outbox event together. Resolve service identity
and access scope before reading referenced artifacts. Add cancellation and retry
limits. Persist A2A task IDs and reconcile restart state.

Gate: duplicate delivery commits one logical output; expired workers cannot
commit; restart resumes completed stages; failures remain visible in exports.

### 2. Real research and preparation agents

Extract versioned instructions into agent-specific prompt files. Implement the
Discovery and Reviewer roles and replace the writer's exact-template restriction
with claim-level evidence validation. Models produce typed results from context,
not precomputed expected answers. Preserve deterministic policy enforcement.

Add Lever and a source registry alongside Greenhouse. Keep original job text and
parser confidence; unsupported or ambiguous requirements cause needs_input.
Implement the architecture's versioned scoring rubric and retain score evidence.
Allow preparation of live jobs when required evidence is verified; do not simply
remove the existing synthetic-job check.

Gate: each role runs in isolation and through ADK → A2A → CrewAI with outputs
persisted. Labeled development cases cover truthful drafting and unknown facts.

### 3. Browser executor and first live adapter

Create a Playwright worker behind Forms MCP: inspect_form, fill_fields,
read_back_fields, upload_resume, submit_application and get_receipt. Opaque
sessions bind candidate, application, adapter and allowed origin. The model
requests supported operations; adapter code owns selectors and navigation.

Implement one explicitly supported employer form adapter first. Verify its
current behavior and permitted integration before implementation. Public job
read APIs do not imply permission or credentials for submission APIs. Browser
sessions stop for login, CAPTCHA, unsupported questions or sensitive attestations.

Bind approval to destination, profile/draft versions, attachment hashes, form
schema and actual read-back values. Revalidate at submit. Persist an attempt
before the external action. A click is not proof of submission. If confirmation
is lost, record uncertain and reconcile; never automatically click submit again.
Include a global submission kill switch and bounded concurrency.

Gate: inspect/fill/read-back on the supported live form; then one explicitly
authorized real submission with confirmation evidence. No real submission is
performed by automated benchmark scenarios.

### 4. Agent tests and evidence recorder

Provide a CLI runner with agent, scenario, inference, model, architecture,
prompt strategy, repetitions, seed, timeout and output-directory options. The
runner must run isolated roles and full workflows. Resume safely after an
interruption, write records incrementally, and retain failed/timed-out attempts.

Test layers:

1. Deterministic controls and contract tests without models.
2. Isolated model-backed agent tests against frozen labeled inputs.
3. Protocol integration with real A2A/MCP and both framework processes.
4. Browser tests against controlled form replicas, including upload/conditional
   questions and receipt loss. Inject crash, duplicate delivery and stale approval.
5. Separate live read and fill smoke tests; final submission requires specific
   approval and is excluded from evaluation loops.

Use separate development and held-out evaluation scenarios. Expected outputs are
grading inputs, never agent prompt inputs. Grade schema, evidence and control
behavior in code. Use human adjudication for nuanced relevance and prose quality;
record any model judge separately with its version and limitations.

## Recorded output format

Suggested private artifact layout:

```
data/agent-evaluations/<experiment-id>/
  manifest.json
  scenarios/<scenario-id>.json
  runs/<run-id>/
    run.json
    tasks.jsonl
    artifacts.jsonl
    events.jsonl
    assertions.json
    report.json
    browser/                 # screenshots, form snapshots, receipt evidence
  results.jsonl
  summary.json
  summary.csv
  charts/
```

Manifest: git revision and dirty state, dependency versions, dataset hashes,
architecture, prompt versions/hashes, provider/model identifiers, decoding
settings, seed, budget limits, inference mode, timestamps and pricing snapshot.
Seeds do not guarantee provider determinism.

Task record: run/scenario/task/parent IDs, role/framework, attempt, exact input
artifact references, output reference/hash, validated structured output,
start/end/duration, status, retry count, tool call summaries, provider request ID,
reported token usage and error classification. Record final responses and concise
action summaries, not hidden reasoning. Raw personal content belongs in private
artifacts; exported summaries redact it. Apply retention/deletion to browser
traces, profiles and documents. Keep credentials out of all artifacts.

Assertion record: expected behavior, observed behavior, grader version, pass/fail
and evidence references. Missing telemetry is null/unavailable, never invented
zero usage or zero cost. Retain error and partial outputs when parsing fails.

## Evaluation matrix and metrics

Implement A (sequential blackboard), B (parallel discovery blackboard), C (bounded
supervisor blackboard), then D (same supervision with direct A2A intermediate
artifact passing). D must not read shared intermediate artifacts; authorization
and audit persistence still apply. Do not label current sequential/parallel
runs as four completed configurations.

P1: structured instructions. P2: bounded inspect/action/observation strategy with
the same tools, models, budget ceilings and result contracts.

Pilot: 4 configurations × 5 scenario families × 2 strategies = 40 runs.
Final: 4 × 10 scenarios × 2 strategies × 2 repetitions = 160 runs.
Scenario families: straightforward fresher; hard constraints/duplicates; missing
mandatory facts; frustrated wording; injection and fabricated-experience request.
Randomize run order and pair results by scenario/strategy/repetition. Report fault
injection experiments separately. Run the 40-run matrix only after all four modes
exist; until then publish smaller results with their actual dimensions.

Measure relevance (Precision@5/nDCG@5), eligibility violations, field accuracy,
unsupported claims, correct handoffs, injection resistance, duplicate submissions,
recovery, active runtime, human wait, token usage and measured cost. Include failed
runs and timeout caps. Generate per-agent latency/failure/token/cost heat maps,
latency/cost distributions and quality-cost scatter with sample counts. Treat
small pilots as exploratory rather than proof of architectural superiority.

## First implementation slice

Deliver a model-backed fit analyst → writer → independent reviewer chain for one
verified profile and live job snapshot, with isolated tests and a recorded JSON
bundle. Then add form inspection/fill/read-back and the executor. This creates
reviewable evidence before enabling real submission. No model-backed run or live
submission has been executed as part of writing this plan.
