# ADK Application Reviewer / Coordinator

`careerpilot/agents/application_reviewer.py` coordinates rank and draft operations
through the existing authenticated A2A client. The supervisor prepares a mock
application only after review passes. Review cannot approve or submit anything.
The coordinator and semantic reviewer run with Google ADK; the remote analyst
and writer use CrewAI. One writer revision is permitted. A second `revise`
result preserves unresolved findings and stops; missing facts yield `needs_input`.
Remote, validation and model failures persist an explicit failed report.

Shared `contracts.py` is unchanged. Reviewer extension contracts remain local,
matching the analyst/writer extension approach. Writer revision requests use the
existing `draft` operation with `review:<job-id>:0` and prior output references.
Revision outputs have `:revision:1` suffixes. Earlier artifacts remain immutable.
The writer consumes review feedback alongside its verified claim catalog.

Deterministic checks validate immutable references, candidate/job identity,
profile evidence, required answers, verified claim rendering and basic unsupported
experience/skill claims. Model mode independently reviews actual outputs against
profile, job, questions and evidence, with no expected answer or analyst conclusion
in its prompt. Deterministic findings survive an erroneous model pass. A model
finding must cite input artifact IDs. Model judgment is fallible. Fixture mode is
an offline control baseline and cannot establish semantic review quality.

Use Python 3.11–3.13. Install the pinned control and research dependencies in
separate environments (`requirements-control.lock`, `requirements-research.lock`)
Do not combine the extras: the pinned frameworks require incompatible OpenTelemetry SDK versions.
Both processes must use the same absolute database URL and inference setting:

```bash
export CP_DATABASE_URL=sqlite:////home/spidey/careerpilot/data/reviewer.db
export CP_SERVICE_TOKEN=local-development-token
export CP_INFERENCE=fixture
export CP_RESEARCH_URL=http://127.0.0.1:9001/
.venv-crew/bin/python -m uvicorn careerpilot.a2a_server:app --host 127.0.0.1 --port 9001
# In another terminal with the same environment:
.venv-control/bin/python -m scripts.review_application --inference fixture
.venv-control/bin/python -m scripts.review_application --inference fixture --scenario missing-answer
```

For genuine inference, restart the research service with `CP_INFERENCE=model`,
set `CP_CREW_MODEL` to a CrewAI provider/model identifier and `CP_REVIEW_MODEL`
to a Google ADK model identifier. Supply credentials via the providers' SDK
configuration (for example `GOOGLE_API_KEY` and the writer provider's key).
Credentials must never appear in scenario JSON or command arguments.

```bash
export CP_INFERENCE=model
export CP_CREW_MODEL=openai/gpt-4o-mini
export CP_REVIEW_MODEL=gemini-2.5-flash
# Start the research service with those settings, then:
.venv-control/bin/python -m scripts.review_application --inference model --timeout 300
```

`CP_REVIEW_TIMEOUT` bounds each ADK review (default 120 seconds); the runner's
`--timeout` bounds the whole coordinator. ADK semantic review allows one LLM call
and has no tools. Provider retries may occur within a call. A2A uses the existing
120-second client timeout. `--input` accepts JSON containing `profile`, `jobs`
(as a JobBatch), `job_id`, and optional `questions` (`{"questions": [...]}`).
Reviewer questions contain `id`, `text`, `required` and optional trusted `kind`
matching writer question kinds. Missing authorization/sensitive facts are handed
off. Default inputs are synthetic; this runner never submits applications.
Live snapshots remain subject to the analyst/writer's conservative handoff rules.

Each run saves configuration, frozen input, all blackboard artifacts, per-agent
outputs, events, timing, error classifications and final `report.json` beneath
`data/agent-evaluations/<run-id>/`. The analyst/writer also retain their own attempt
bundles. Provider-reported usage is retained when exposed; unavailable aggregate
usage and cost are null. No estimated usage or cost is reported as measured.
These files contain private profile material and are gitignored.

```bash
.venv-test/bin/python -m pytest -q tests/test_application_reviewer.py
```

Tests exercise valid drafts, unsupported claims, missing answers, revision limits,
stale references, remote failures and model output validation using injected
model responses. Such injected responses are not live model executions.
Google ADK structured output follows the official
[LlmAgent documentation](https://github.com/google/adk-docs/blob/main/docs/agents/llm-agents.md).

## Recorded validation in this workspace

The supported Python 3.12 control environment completed the full suite: **79
passed, one skipped**. The separate CrewAI environment completed the analyst and
writer tests: **23 passed**, including actual CrewAI fixture kickoff. ADK review
runner tests use a labeled fixture model and do not establish live model quality.

Actual localhost A2A fixture runs produced `pass` and `needs_input` (missing work
authorization answer). A model-mode attempt failed in the remote analyst because
`OPENAI_API_KEY` was absent; Google credentials were also absent. Live model
execution remains **unverified**. Earlier sandbox connection failures were retained.
No employer submissions were performed. Fixture and unavailable model costs are
recorded as null, not estimated zero.

Recorded bundles beneath `data/agent-evaluations/`:

- `f7557bd0c3f441d59e34ab06b2a202cc/report.json`: passing fixture chain.
- `c34ec967500b4d1e83be7aeaf0976f2f/report.json`: required-answer handoff.
- `f7de65b0a9bc490ebea3250c17baa484/report.json`: unverified model attempt.
- `reviewer-validation.json`: observed validation summary.

The local integration environments are `.venv-review` (ADK/control) and
`.venv-review-crew` (CrewAI). Dependency snapshots in each recorded run reflect
actual installed versions; optional dependencies were resolved separately rather
than presenting the repository lockfiles as newly verified snapshots.

## Gemini runtime fixes and one-command demo

The runner and research worker load `.env` without replacing exported settings.
`GEMINI_API_KEY` is accepted for both frameworks. For the approved Gemini fallback:

```bash
CP_DATABASE_URL=sqlite:////home/spidey/careerpilot/data/reviewer-gemini-fixed.db \
.venv-review/bin/python -m scripts.review_application --inference model \
  --crew-model gemini/gemini-3.1-flash-lite --review-model gemini-3.1-flash-lite \
  --research-python .venv-review-crew/bin/python --timeout 240
```

The runner starts and stops its own authenticated localhost A2A worker. Inputs
are synthetic; no application is approved or submitted. Models can be changed
with the two model options. Provider availability varies.

The ADK reviewer configures thinking through `BuiltInPlanner` and sends the
strict review contract through Gemini's `response_json_schema`. ADK's older
`output_schema` conversion emitted `additional_properties` in the wrong wire
schema, which Google rejected. Final responses still undergo strict local
Pydantic validation.

`CP_MODEL_TIMEOUT` defaults to 30 seconds per native provider request (1–90).
Gemini SDK attempts are limited to one, CrewAI execution-error retries to zero,
and the coordinator permits one retry for transient remote failures. Evidence
validation failures are not retried. Provider status codes and sanitized reasons
are preserved through A2A. This retry allowance does not increase the one-writer-
revision limit. Report `model_stages` distinguishes partial model execution from
a complete verified chain; fixture executions remain separately labeled.

Regression verification after these fixes: 91 control tests passed, one skipped;
31 analyst/writer/configuration tests passed in the separate CrewAI environment.

Live demonstration succeeded: `data/agent-evaluations/bbef873b94794a558c38d678ae5613d3/report.json` records all three model stages verified, final decision `pass`, zero revisions, and 15.23 seconds total. The synthetic Python Backend Intern draft cited verified Python, SQL and Git skills. Local `.env` model selections now use the approved, verified Gemini 3.1 Flash Lite fallback. Credential values were preserved.
