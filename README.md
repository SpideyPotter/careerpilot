# CareerPilot

A working **first vertical slice** of the multi-agent career assistant. Google ADK coordinates the workflow, a separate CrewAI service ranks jobs and prepares a grounded draft through **A2A 0.3**, and two **MCP servers** supply jobs and document tools. Both services use a shared durable blackboard.

The dashboard supports profile entry, PDF text extraction, search, eligibility explanations, application editing, exact-payload approval, mock submission, callback activity, latency heat maps, artifact provenance and Pydantic JSON export.

**This is a single-user prototype. All submissions go to a local mock ledger. Default inference is deterministic fixture output executed through real CrewAI tasks; it is not a live LLM.** No provider credentials are needed for that mode. The ADK supervisor is a deterministic custom workflow agent, not an LLM planner.

## Run locally

Requirements: Python 3.12 recommended; Python 3.11–3.13 supported by project metadata. Commands below are for macOS/Linux. Run them inside this folder.

Keep the frameworks in separate environments to avoid dependency collisions:

```bash
python3 -m venv .venv-control
.venv-control/bin/python -m pip install -r requirements-control.lock
.venv-control/bin/python -m pip install --no-deps -e .
python3 -m venv .venv-crew
.venv-crew/bin/python -m pip install -r requirements-research.lock
.venv-crew/bin/python -m pip install --no-deps -e .
.venv-control/bin/python scripts/dev.py
```

Open **http://localhost:8000** after both services start. The first import of the framework dependencies may take a while. The API documentation is at `/api/docs`.

1. Click **New search**, then **Use example**.
2. Review the synthetic profile and tick the verification checkbox.
3. Start a search. Two fixture boards return eight records; deduplication keeps seven jobs.
4. Open **Applications** to review the highest-scoring eligible draft, or prepare another eligible match.
5. Save any edits, approve the exact draft, then submit to the mock portal.
6. Inspect **Agent activity** and **Shared blackboard**. Export the JSON report from Job search.

Local mode binds both services to loopback. SQLite persists at `data/careerpilot.db`. `scripts/dev.py` generates an ephemeral internal service token. Optional `CP_API_TOKEN` protects the dashboard/API; if configured, enter it in the login dialog. This is shared-owner authentication, not a multi-tenant account system. Never expose the unauthenticated local mode publicly.

## PostgreSQL containers

```bash
python3 scripts/configure.py
docker compose up --build
```

Read `CP_API_TOKEN` from your local `.env` to unlock the dashboard. The configurator creates random secrets and refuses to overwrite an existing file. Compose keeps the database and research service private and publishes the dashboard only at `127.0.0.1:8000`. It uses a persistent PostgreSQL volume. To deploy on a cloud VM, add an authenticated HTTPS reverse proxy, backups and monitoring; the project has **not** been deployed to cloud by this build.

The container setup is supplied but has not been executed in the build environment. SQLite is the tested backend; PostgreSQL uses the same SQLAlchemy schema and still needs its own integration test. There are no production migrations yet; `create_all` initializes an empty database.

## What actually runs

1. FastAPI validates a `RunRequest` and persists a queued run.
2. The single ADK control worker claims it and executes a custom `BaseAgent` through an ADK `Runner`.
3. ADK calls `validate_profile` in the Documents MCP server over the real stdio protocol.
4. ADK calls the Jobs MCP server once per source, sequentially or concurrently.
5. Immutable profile and job artifacts are committed to the blackboard.
6. An official-SDK A2A message goes to the separate CrewAI process with run-scoped artifact references.
7. CrewAI reads the shared artifacts, executes its task/guardrail/callback, commits results and returns an A2A artifact reference.
8. A second CrewAI task prepares the selected draft. The supervisor creates an application awaiting review.
9. The application API enforces version/hash/expiry checks and writes a mock receipt transactionally after explicit approval.

Artifacts are immutable and hash-checked. Application edits use optimistic concurrency and clear approval. Mock submission retries return the same receipt. Duplicate candidate/job submissions across runs are blocked. Startup marks abandoned running searches as interrupted; explicit retry reuses immutable completed stages.

The mock ledger is not Playwright automation, and its atomicity must not be generalized to arbitrary external websites. An external submission can have an uncertain outcome; browser receipt reconciliation is a future milestone.

## Inference and sources

`CP_INFERENCE=fixture` is the tested default. The custom `FixtureLLM` returns a known contract while exercising the real CrewAI agent/task stack. Skill-match scores are a simple documented overlap percentage after experience/location eligibility checks. They are not predictions of hiring success; the target-role field currently labels the search and is not part of the scoring algorithm.

`CP_INFERENCE=model` enables an experimental CrewAI provider path with `CP_CREW_MODEL` and the provider's required credentials supplied to the research process. This path is **not tested with paid models**, not metered yet, and intentionally requires preserving the grounded contract. It is not the final creative tailoring workflow. ADK remains a deterministic supervisor. Do not use this mode for evaluation claims yet.

Fixture sources are synthetic. The Jobs MCP server also implements a fixed-origin, read-only Greenhouse adapter. Supply the employer's board slug. Unparsed experience and skill requirements remain unknown, so live jobs require manual review and cannot be auto-prepared or submitted. Live retrieval was verified against Duolingo’s public board. The dashboard defaults to Greenhouse and shows company careers and individual application links, plus the listing description. Enter a board slug such as `duolingo` in the search form. Lever and general web search are future adapters.

PDF extraction uses pypdf through MCP. Extracted text is shown for the user to review, not automatically promoted into profile facts. DOCX parsing and richer resume mapping remain future work.

## Verification

```bash
.venv-control/bin/python -m pytest -q
.venv-control/bin/python scripts/smoke.py
```

The smoke test launches both framework services, a temporary database, real A2A and MCP connections; it checks cross-service outputs, authentication, pre-approval blocking, mock submission and idempotency. It cleans up processes and temporary candidate data. See `docs/VERIFICATION.md` for measured results and limits.

A first pilot runner is available against an already-running fixture-mode server:

```bash
.venv-control/bin/python scripts/evaluate.py --repeats 4
```

This produces 40 records: two search patterns × five synthetic profile cases × four repeats, including failures. It writes `data/evaluation.json`. It is a **plumbing/timing pilot**, not the architecture specification's four-configuration, two-prompt experiment. Hierarchical planning, peer-to-peer mode, prompt variations, labeled quality datasets, pricing and boxplots remain to be implemented. Do not present deterministic fixture scores as model benchmark results.

## Implementation status against project criteria

| Requirement | v0.1 status |
|---|---|
| Blackboard/context sharing | Implemented, used across the two processes; SQLite tested, PostgreSQL configuration supplied |
| At least two MCP tools | Implemented and exercised: profile validation and job search in separate MCP servers; PDF parsing also implemented |
| Pydantic structured outputs | Implemented at contracts, references and final report |
| Agentic patterns | Sequential/parallel discovery implemented; hierarchical LLM planner and P2P comparison pending |
| Callback monitoring | ADK before/after callbacks, CrewAI task callbacks and guardrails, MCP/A2A timing events; dashboard heat map |
| A2A interoperability | Implemented and tested with official A2A SDK transport and a real CrewAI remote worker |
| CrewAI and ADK only | Implemented; no additional agentic framework introduced |
| Security/guardrails | Initial typed contracts, immutable artifacts, scoped references, draft approval, duplicate protection, restricted tools and API/service tokens |
| Observability | Persisted audit events and provenance implemented; distributed OpenTelemetry exporter/cost telemetry pending |
| 40-run evaluation | Two-pattern fixture runner provided; full labeled experiment and plots pending |
| Cloud deployment | Docker/Compose supplied; cloud deployment pending |

## Limits before production

- One control worker, one owner. No tenant isolation or horizontally safe task leases yet.
- Blackboard access is through a shared Python storage layer, not a separate authorization-enforcing Blackboard API yet.
- A2A task lifecycle uses the SDK's in-memory task store; application artifacts persist. Restart recovery reissues work using cached committed artifacts, not durable protocol task polling.
- No transactional outbox dispatcher, cancellation endpoint, user accounts or session revocation interface yet.
- Audit entries are application-generated database rows; they are not tamper-proof and do not expose hidden model reasoning.
- User edits are user-authored assertions. They clear approval; the prototype does not automatically prove every new sentence true.
- No browser autofill, real application submission, employer status tracking, or live unattended actions.
- Keep profile data local while developing; implement retention/deletion, document sandboxing, robust egress controls and secret rotation before public deployment.

## Source layout

| Path | Responsibility |
|---|---|
| `careerpilot/agents/supervisor.py` | Google ADK workflow and callbacks |
| `careerpilot/agents/research.py` | CrewAI tasks, explicit fixture inference, guardrails |
| `careerpilot/a2a_server.py`, `a2a_client.py` | Cross-process protocol transport |
| `careerpilot/mcp_servers/` | Jobs and documents servers |
| `careerpilot/store.py` | Blackboard, audit log, approvals and mock ledger |
| `careerpilot/contracts.py`, `policy.py` | Data contracts and deterministic business validation |
| `careerpilot/api.py`, `static/` | Application API and dashboard |
| `tests/`, `scripts/` | Control tests, E2E smoke test, local runner and pilot evaluator |

Next milestone: add a real mock-portal browser adapter with inspect/fill/read-back/receipt capture, then a durable task queue and OpenTelemetry export. Only after that should live submission adapters and the full architecture comparison be enabled.

## Production hardening in progress

Set `CP_ENV=production` on both services to require credentials of at least 32
characters. The control service requires distinct `CP_API_TOKEN` and
`CP_SERVICE_TOKEN`; the research service requires `CP_SERVICE_TOKEN`. Production
session cookies require HTTPS. Terminate TLS at your reverse proxy and configure
trusted proxy forwarding explicitly. Both services reject request bodies over
3,000,000 actual bytes, including chunked bodies. Successful API responses use
`Cache-Control: no-store`.

GitHub Actions runs the control, policy, adapter and security regression tests on
Python 3.11–3.13. This does not run the separate ADK/CrewAI end-to-end smoke test.
The production limitations listed above still apply: these guards do not add
multi-user accounts, migrations, durable protocol tasks or real submissions.

JobSpy discovery and a Workday browser executor are available as optional
integrations. See [setup, API/MCP tools, approval controls and controlled browser
demo](docs/DISCOVERY_AND_BROWSER.md). Real employer submission remains disabled by
default and was not performed during implementation.

The default product flow is now search → resume/project assessment → shortlist →
actual application-form inspection and filling. Searching no longer generates
speculative motivation drafts. See [product workflow](docs/PRODUCT_WORKFLOW.md)
for implemented behavior and current limits.

The primary GUI now saves candidate data and preferences for a
[persistent backend job pool](docs/BACKGROUND_JOB_POOL.md). Collection, freshness
tracking, matching and eligible-job preparation run in the backend while the
services are running; the GUI is not required to initiate each search.
