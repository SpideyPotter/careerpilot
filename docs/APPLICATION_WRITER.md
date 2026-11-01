# Application Writer

`careerpilot.agents.application_writer` owns local Pydantic extension contracts;
shared `contracts.py` is unchanged. The existing research `draft` operation and
A2A server dispatch to this writer. No browser or submission capability is added.

Use Python 3.11–3.13 and the repository's pinned research dependencies:

```bash
python3.12 -m venv .venv-research
.venv-research/bin/pip install -e '.[research,test]'
CP_CREW_MODEL=openai/gpt-4o-mini .venv-research/bin/python -m careerpilot.agents.application_writer docs/examples/application-writer.json --inference model
.venv-research/bin/python -m careerpilot.agents.application_writer docs/examples/application-writer.json --inference fixture
```

Supply the provider credential through its SDK environment configuration (for
example `OPENAI_API_KEY`); never put credentials in input JSON. `CP_CREW_MODEL`
selects the CrewAI provider/model identifier. Requests use temperature zero,
60-second provider timeout, no tools, no delegation, and two agent iterations.
Provider retries mean this is not a strict wall-clock deadline.

The input contains a verified Profile, selected Job, eligible Match, and inspected
questions. Question `kind` is a trusted mapping supplied by the form inspector or
caller, never inferred from external instructions. Supported kinds are motivation,
skills, experience, name, email, role and locations. Other questions and sensitive
attestations lack verified facts in the current Profile contract and produce a
specific handoff when mandatory. Supply new verified facts through a future
coordinated contract extension rather than adding them to question text.

The model independently selects and orders relevant typed claims per question;
no expected answer is supplied to model mode. Code validates the exact question
set, claim IDs, allowed facts per question, uniqueness and length, then renders
claim text with field-level evidence paths. This is constrained composition:
it does not yet support unrestricted model-written cover-letter prose or nuanced
paraphrases. Citation membership alone cannot establish that free prose is true.
Fixture mode uses the same CrewAI task but a labeled deterministic baseline.
Questions and listings are marked untrusted and cannot grant tools or claims.

For A2A, use the existing AgentRequest(operation="draft") with profile, jobs and
matches artifact refs. Optionally include an artifact of kind
`application-schema:<job-id>` with `{"questions": [...]}`. Live preparation also
requires `source-snapshot:<job-id>` with source_url, fetched_at (timezone-aware
ISO timestamp), and snapshot_sha256 (policy.digest of the complete Job dump).
The URL must equal the job HTTPS URL. Deterministic eligibility must agree with
the eligible input assessment. The writer does not fetch URLs or establish source
trust itself; the research service must supply the integrity-checked observation.
The current fit analyst conservatively marks live jobs unknown until mandatory
requirements have been verified. Do not relabel such an assessment as eligible
without that verification.

Rich/schema and live requests return a `WriterResult` artifact with prepared or
needs_input status, answers, claim references and missing facts. The existing
single-field synthetic workflow retains its legacy Draft output for supervisor
compatibility and also persists the detailed writer artifact. The writer binds
its cache to the full input digest and rejects changed input or inference mode.

Records go to `data/agent-evaluations/application-writer/<attempt-id>/` (private,
gitignored), configurable using `CP_WRITER_RECORD_DIR` or `--output-dir`.
They contain input, prompt/hash, raw structured response, validated output,
evidence mappings, timestamps, inference/model configuration, duration and
failure classification. Failed attempts are retained. Tokens, provider request
ID and cost remain null when unavailable. Files contain private profile content;
directory permissions are 0700 and file permissions 0600. Provider exception
messages are excluded to avoid leaking credentials. Input JSON validation occurs
before execution records are created by the CLI.

Validation:

```bash
.venv-test/bin/python -m pytest -q tests/test_application_writer.py tests/test_controls.py tests/test_live_jobs.py
```

In this workspace these checks passed (27 passed, one skipped). The installed
Python is 3.14; CrewAI 1.15.28 requires Python below 3.14 and is absent. Actual
fixture and model kickoff attempts failed with ModuleNotFoundError and were
recorded. Model inference and full A2A execution remain unverified; no model
quality or execution-success claim is made.
