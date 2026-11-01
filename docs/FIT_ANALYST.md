# Fit Analyst

The research service's existing A2A `rank` operation dispatches to
`careerpilot.agents.fit_analyst`. It resolves immutable profile/job references,
commits `fit-details` (components and missing information), and commits the existing
`MatchBatch` as `matches` for downstream consumers. Shared contracts are unchanged;
new detail contracts are local to the Fit Analyst. No other agent implementation
was present to coordinate with during this task.

Model mode uses CrewAI to assess role alignment, explanations, citations and missing
facts from profile/job inputs. No expected answer is included in its prompt.
Ordinary code computes skills, experience and location components, applies the
45/25/20/10 rubric, validates job sets and evidence IDs, and enforces hard experience
and location constraints. Missing skills mean missing evidence, not an invented
qualification. Model explanations are fallible; citation IDs are validated but
semantic entailment still requires review.

The v0.1 Job schema does not represent every mandatory requirement. Live jobs
therefore remain unknown pending confirmation of free-text requirements. Structured
fixture jobs can be eligible. Detected injected instructions cause manual review;
the model has no tools, memory, delegation or submission capability. Detection is
defense in depth, not proof that all malicious text can be recognized.

Use Python 3.11–3.13, per pyproject.toml, and install the pinned research dependencies:

```sh
python -m pip install -r requirements-research.lock
python -m pip install -e .
python -m pip install 'crewai[google-genai]==1.15.28'  # Gemini support
python -m careerpilot.agents.fit_analyst data/agent-evaluations/fit-analyst/input.json --inference fixture
export CP_CREW_MODEL=openai/gpt-4o-mini
# Set the provider credential through your environment/secret manager.
python -m careerpilot.agents.fit_analyst data/agent-evaluations/fit-analyst/input.json --inference model
```

For the existing service use `CP_INFERENCE=model`, `CP_CREW_MODEL` and provider
credentials, then run `uvicorn careerpilot.a2a_server:app --port 9001`. Existing A2A
callers continue to use operation `rank` and blackboard input references. Fixture
mode is a deterministic baseline and does not call CrewAI or a provider; it is
not evidence of model quality or protocol interoperability.

`CP_FIT_RECORD_DIR` controls service records; CLI `--output-dir` controls isolated
records. Default: `data/agent-evaluations/fit-analyst/<attempt-id>/`. Each attempt
saves exact input, raw structured response when available, final output, mode,
prompt hash/version, timestamps, elapsed time, and failure class. Token usage,
provider request IDs and cost are null when unavailable. Provider error strings
are excluded to avoid leaking credentials. Records contain private candidate/job
data: restrict access and apply your retention policy. The included sample is
synthetic. Existing cached matches return the immutable prior artifact; use a new
run to compare inference modes.

Validated execution on 31 October 2026:

- Created `.venv-research` with Python 3.12.16, pinned CrewAI 1.15.28 and
  `google-genai` 1.65.0. The optional Gemini integration selected tenacity 9.1.4
  and websockets 16.1.1; the base research lock was not modified.
- 32 targeted tests passed in this supported Python environment.
- A real loopback A2A service successfully processed fixture `rank`, committed
  matches to a dedicated blackboard, and passed job-set, citation and hard
  experience assertions. See `data/agent-evaluations/fit-a2a-demo/execution.json`.
- The isolated CrewAI model run and the model-backed A2A run both reached Google
  but failed with HTTP 503 UNAVAILABLE (high demand). These are actual provider
  execution failures, not configuration preflights. Model assessment quality and
  successful model output remain unverified. Failure records are retained under
  `data/agent-evaluations/fit-analyst/`.

The project `.env` now selects `CP_CREW_MODEL=gemini/gemini-3.8-flash` and contains
`GEMINI_API_KEY`. The CLI automatically loads `.env` for model mode (existing
process environment takes precedence). Run from the project root:

```sh
.venv-research/bin/python -m careerpilot.agents.fit_analyst \
  data/agent-evaluations/fit-analyst/input.json --inference model
```

Use `--env-file PATH` to choose another configuration file. The service still
expects its configuration in its process environment. No provider fallback is
selected automatically. Synthetic evaluation inputs are used for this demo;
these results do not establish performance on live job listings.
