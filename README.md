# CareerPilot

CareerPilot is a career assistant built with Google ADK,
CrewAI, A2A 0.3 and MCP. Save a verified profile and resume/project evidence;
the backend collects job listings, retains a persistent job pool and assesses fit.
Select a job, inspect the actual application form, fill verified answers, then
review and approve the exact payload before submission.

Search produces a shortlist. It does not generate speculative cover letters or
application answers. Missing facts and unknown requirements require user input.

## Run locally

Python 3.12 is recommended (3.11–3.13 supported). Keep control and CrewAI in
separate environments to avoid framework dependency conflicts:

```bash
python3 -m venv .venv-control
.venv-control/bin/python -m pip install -r requirements-control.lock
.venv-control/bin/python -m pip install --no-deps -e .
python3 -m venv .venv-crew
.venv-crew/bin/python -m pip install -r requirements-research.lock
.venv-crew/bin/python -m pip install --no-deps -e .
.venv-control/bin/python -m pip install -e '.[discovery,browser]'
PLAYWRIGHT_BROWSERS_PATH="$PWD/data/playwright" .venv-control/bin/python -m playwright install chromium
.venv-control/bin/python scripts/dev.py --inference fixture
```

Open **http://localhost:8000**. API documentation is at `/api/docs`.
The launcher finds `.venv-crew`, `.venv-review-crew` or `.venv-research`. Use
`--research-python /path/to/python` to select another environment.

1. Sign in, open **Your profile**, enter facts or upload a PDF, and review the extracted fields.
2. Add search preferences, projects and any verified reusable answers. Confirm the
   facts and save to enable background collection.
3. Open **Jobs** to view collected offers, descriptions, source links and fit
   assessments. The services must stay running for background collection.
4. Open a supported, explicitly allowed Workday form in **Application workspace**.
   Complete missing fields and upload your resume. Login, CAPTCHA and unsupported
   controls require a handoff.
5. Review the actual filled payload. Approval is tied to its values, destination
   and attachments. Browser submission is disabled by default.

Fixture inference exercises real framework tasks without provider calls. Job
collection still contacts the selected job boards; fixture inference does not
replace live discovery. The smoke test below provides a fully synthetic local
acceptance flow without job-board access.

For model inference, configure `CP_CREW_MODEL` and the provider credential in your
local `.env` or environment, then run with `--inference model`. Do not put keys in
chat or source control. The independent reviewer also uses `CP_REVIEW_MODEL`;
Gemini review identifiers can be derived from the configured `gemini/` CrewAI
identifier. Merely having a credential present does not enable model inference.
Provider failures remain visible rather than becoming successful fixture output.

SQLite persists at `data/careerpilot.db`. Visitors can browse shared live jobs.
Create an account and sign in to save a profile, import resume evidence, and work
on applications. Collection reuses identical searches across accounts and
publishes the listings to one job pool. Fit assessments remain private.

If you are upgrading an existing single-owner workspace, run this command on
the project host before registering your email in the dashboard:

```bash
.venv-control/bin/python scripts/claim_workspace.py
```

The command prompts for the owner's email and password locally and assigns the
existing profile and run history to that account. The control and research
services bind to loopback by default. The launcher creates a service token for
private control-to-research traffic if absent.

The shared pool imports open roles from configured employer careers pages and
their official hiring feeds. Collection does not filter by a candidate's role or
location. Fit scoring and the application queue are evaluated separately.
Add employer careers URLs with the optional local `CP_OFFICIAL_CAREERS` JSON
mapping from company name to careers page. Browser filling currently supports Workday and Ashby.

## Verify the local workspace

```bash
PLAYWRIGHT_BROWSERS_PATH="$PWD/data/playwright" .venv-control/bin/python -m pytest -q
.venv-control/bin/python scripts/smoke.py
.venv-control/bin/python scripts/evaluate.py --repeats 1
```

The smoke test exercises account sign-in and isolation, ADK, CrewAI, A2A, both
MCP servers, and a controlled Chromium submission. Add `--inference model` to
the smoke command to use the configured provider. The fixture pilot compares
sequential and parallel discovery using an isolated database.

Open the dashboard signed out and confirm Jobs loads from the shared live pool.
Sign in with your account and check that your saved profile and resume evidence
appear. Sign out and confirm the public job list is still available. To verify
account isolation, repeat with a second authorized account and check that the
first account's profile, runs, uploads, and applications are inaccessible.

## Capabilities and boundaries

- Immutable, hash-checked blackboard artifacts, Pydantic contracts, provenance and
  callback/timing events across processes.
- Persistent profile, resume evidence, job pool, freshness tracking and preparation
  queue. Exact facts fill supported form fields; missing information stays explicit.
- India-prioritized discovery: Indeed/Naukri through JobSpy, official Razorpay
  and Freshworks career feeds, and Himalayas listings explicitly including India.
  LinkedIn, Remotive, Jobicy, Arbeitnow and a read-only Greenhouse adapter are
  also available. Live listings with unknown
  eligibility cannot be automatically prepared.
- Persistent in-app questions for missing employer answers, failed resume uploads
  and uncertain submissions. Replies fill and verify actual form fields; they do
  not grant submission approval. See [live sources and notifications](docs/LIVE_SOURCES_AND_NOTIFICATIONS.md).
- Workday browser adapter, controlled portal, attachment binding, approval expiry,
  duplicate protection and uncertain-outcome recording. An uncertain submission
  requires reconciliation, never an automatic second click.
- Separate fit analyst, writer and independent reviewer for recorded agent trials;
  the product requests writing only when an actual inspected form needs it.

Arbitrary ATS automation, production migrations, distributed task leases,
cloud deployment and production monitoring remain outside the verified local product. Model review is fallible.
The small synthetic benchmark is not a labor-market quality evaluation.

[Product workflow](docs/PRODUCT_WORKFLOW.md) ·
[Background collection](docs/BACKGROUND_JOB_POOL.md) ·
[Discovery and browser configuration](docs/DISCOVERY_AND_BROWSER.md) ·
[Architecture](docs/ARCHITECTURE.md) ·
[Future implementation plan](docs/AGENT_IMPLEMENTATION_PLAN.md)

## Containers and production

```bash
python3 scripts/configure.py
docker compose up --build
```

The configurator creates local random credentials and refuses to overwrite an
existing `.env`. Compose publishes only loopback dashboard access and keeps
PostgreSQL and research private. This configuration has not been verified in the
current acceptance run; SQLite is the tested backend.

`CP_ENV=production` requires a service token of at least 32 characters and HTTPS for session cookies. Public deployment still needs migration tooling, retention and deletion controls, backups, and monitoring.
