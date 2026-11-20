# Pilot results — 2026-11-01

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
