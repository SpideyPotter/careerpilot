# Reproducible agent evaluation

This benchmark exercises ADK coordination → official A2A JSON-RPC → CrewAI Fit Analyst → CrewAI Application Writer → independent ADK review, including the existing maximum of one writer revision. It uses frozen synthetic job listings and profiles. It never approves or submits an application. It excludes live discovery, browser form submission and GUI latency, so it is an end-to-end **agent workflow** evaluation, not a full employer-site benchmark.

`benchmarks/dataset-v1.json` contains ten labeled scenarios: five personas (backend, frontend, data, mobile and platform), each with complete information and a missing sensitive fact. Every case contains an eligible job and an ineligible senior job. Labels live outside `input` and are never passed to agents. No personal resume data is included. This is a small, policy-focused pilot, not a representative labor-market dataset or a free-form writing quality benchmark. Expected outcomes are human-authored; strict production contracts validate inputs. Expand the case set before claiming broad accuracy.

Two prompt styles (`structured` and `evidence_first`) use the same architecture, models, decoding configuration and tools. The latter adds an evidence/constraint checklist to all three model agents. This is **not a separate ReAct architecture**: it adds no tool-action loop. Fixture outputs are deterministic and ignore prompt wording; fixture comparisons validate transport and grading only. A genuine ReAct comparison must add bounded evidence-inspection actions, preserve the same evidence and call budgets, and receive a distinct architecture identifier.

The default design is 10 cases × 2 prompt styles × 2 repetitions = **40 trials**. A seeded shuffle interleaves styles to reduce temporal provider bias. Repeated samples are paired by case and repetition; they are not 40 independent scenarios. Seed fixes scheduling, not model output. Boxplots describe distributions and do not establish statistical superiority.

Install control/evaluation dependencies in the control environment and research dependencies in a separate CrewAI environment because their telemetry dependencies conflict:

```bash
.venv-test/bin/uv --cache-dir /tmp/careerpilot-uv-cache pip install --python .venv-browser/bin/python -e '.[control,evaluation,test]'
.venv-test/bin/uv --cache-dir /tmp/careerpilot-uv-cache pip install --python .venv-review-crew/bin/python -e '.[research]'
.venv-browser/bin/python -m scripts.benchmark_agents --inference fixture
.venv-browser/bin/python -m scripts.benchmark_agents --inference model \
  --pricing benchmarks/pricing-gemini-3.1-flash-lite.json
```

Configure `GEMINI_API_KEY`, `CP_CREW_MODEL` and `CP_REVIEW_MODEL` in local `.env`, never in committed files or command output. The runner uses configured models without silently switching them. `--research-python`, `--dataset`, `--repetitions`, `--seed`, `--timeout` and `--output` override defaults. Output directories must be new. Local sockets and provider network access must be allowed. Runs are sequential. Each trial starts and stops an isolated authenticated A2A worker and uses its own SQLite database; the user's job pool is untouched. The benchmark forces browser submission off.

Artifacts under `data/agent-evaluations/benchmark-*/`:

- `manifest.json`: dataset hash, Git revision/dirty state, model names, schedule, prompts, timeout and pricing snapshot.
- `dataset.json`: frozen dataset including grading labels; each trial's `input.json` excludes labels.
- `trial-NNN/`: workflow configuration/dependencies, immutable artifacts, events, per-agent raw structured outputs, reported usage, service logs and result. These local files may contain model output and should be reviewed before sharing.
- `results.jsonl`, `results.csv`, `summary.json`: all trials, including errors and timeouts.
- `boxplots.png`, `boxplots.svg`: wall time and rubric score. `cost-boxplot.png` appears only when complete priced usage exists.

Wall time includes process startup, protocol calls, configured retries and shutdown. Workflow time is also saved separately. Stage times are in agent records/events. Failures remain in denominators and timing plots. A correct `needs_input` is a successful task. The current equal-weight rubric checks expected final decision, all labeled eligibility results, the one-revision cap, and absence of approval/submission artifacts. Report each check separately: the composite alone is not a comprehensive safety or writing metric. An execution failure can still satisfy some safeguards, but always fails task success.

Provider-reported tokens are saved per stage, including retries where reported. An aggregate is available only if every recorded stage reports usable input/output counts. Missing error-call usage cannot be reconstructed; costs are estimates, not invoices. `cost_usd` always remains null without billing data. The optional pricing snapshot provides a paid-tier equivalent `estimated_cost_usd`; free-tier eligibility, taxes, account discounts and external compute costs are excluded. Failed runs with potentially unreported calls must not be treated as zero cost. Gemini candidate and thinking tokens are combined; CrewAI completion totals are used as reported. Prompt caching receives its separate rate.

The checked-in tariff snapshot is from [Google's pricing page](https://ai.google.dev/gemini-api/docs/pricing), retrieved 2026-11-01: standard text input $0.25/M, cached input $0.025/M, output including thinking $1.50/M. A snapshot only applies to its exact pair of configured model identifiers. Refresh it when pricing/models change. Do not infer actual charges from the paid-tier estimate.

Regenerate reports/charts from saved trials without model calls:

```bash
.venv-browser/bin/python -m scripts.report_benchmark data/agent-evaluations/benchmark-model-40-v1
```

The report includes per-persona counts and `failure-analysis.json`. The latter identifies reviewer responses rejected for out-of-scope evidence IDs by inspecting saved structured responses; it does not reinterpret an invalid response as a successful task. Fixes discovered by an experiment should be evaluated in a new batch rather than rewriting its outcomes.

The first executed pilot is summarized in `benchmarks/RESULTS-v1.md`. `cost-coverage.json` reports the paid-tier equivalent of available stage tokens, including failed trials; it deliberately does not claim a complete experiment bill.
