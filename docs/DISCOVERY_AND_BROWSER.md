# Job discovery and Workday browser execution

CareerPilot can search job boards through JobSpy and fill an explicitly allowed
Workday destination through Playwright. The existing mock-ledger endpoints remain
separate. Browser submission requires a user approval for the actual read-back
payload and the submission kill switch to be explicitly disabled.

## Install and run

Use Python 3.11–3.13. The tested optional dependencies are JobSpy 1.4.1 and
Playwright 1.64.1. CrewAI still requires its separate research environment.

```bash
python3.12 -m venv .venv-browser
.venv-browser/bin/pip install -e '.[control,discovery,browser,test]'
export PLAYWRIGHT_BROWSERS_PATH="$PWD/data/playwright"
.venv-browser/bin/python -m playwright install chromium
```

The workspace's `.venv-browser` is already installed. Its Python runtime lives
under `.python/` rather than a temporary directory. All generated data, browser
profiles and Python environments are gitignored.

## Discovery

The profile form has a **Job boards · JobSpy** source with keywords, location and
site selection (Indeed, LinkedIn or Naukri). Its typed API request is:

```json
{
  "profile": {"name":"Alex","email":"alex@example.test","role":"Software engineering intern","skills":["Python"],"experience_years":0.0,"locations":["Hyderabad"],"verified":true},
  "source":"jobspy",
  "search":{"search_term":"software engineer intern","location":"Hyderabad","sites":["indeed"],"country":"India","results_wanted":10,"hours_old":168}
}
```

POST it to `/api/runs`. The ADK supervisor invokes `search_jobspy` through Jobs
MCP, saves the discovery report and delegates fit assessment through A2A. The
shared `contracts.py` remains unchanged; `DiscoveryRunRequest` is a local extension.

For an isolated read-only search:

```bash
.venv-browser/bin/python -m scripts.search_jobs \
  --search-term 'software engineer intern' --location Hyderabad --site indeed --limit 3
```

Jobs are deduplicated by HTTPS application URL and stored as live/untrusted data.
Structured skills and minimum experience remain unknown until verified. Source
errors and partial results survive normalization. A blocked source is not labeled
as a successful empty search. JobSpy runs without candidate profile content or
provider API keys. Scraping can be rate-limited or blocked. A live smoke test
returned one Hyderabad listing; that does not establish universal board coverage.

## Workday browser workflow

Configure exact origins outside the model context, then start the API:

```bash
export CP_FORM_ALLOWED_ORIGINS=https://zoetis.wd5.myworkdayjobs.com
export CP_BROWSER_HEADED=1
export PLAYWRIGHT_BROWSERS_PATH="$PWD/data/playwright"
.venv-browser/bin/python -m uvicorn careerpilot.api:app --host 127.0.0.1 --port 8000
```

The **Browser application** panel works against the selected saved run. Open the
job URL, start the application, inspect fields, fill explicit answers, upload the
selected PDF/DOCX, and advance supported wizard pages. Login must be completed
manually in the headed browser. Credentials are not accepted by agent tools.
CAPTCHA, ambiguous widgets, unlabeled fields and missing answers produce handoffs.
The adapter uses Workday `data-automation-id` controls for Apply, Next, Submit and
receipt detection; it does not claim universal support for every tenant's custom
questions. Only Workday and explicitly configured loopback test portals are supported.

Every visible field is keyed to an inspected schema. Changes invalidate the
mapping; fills are verified by reading actual values back. Uploads use run-scoped
registered document artifacts with SHA-256 verification. API file upload is capped
at 2 MB; registered files under `data/documents/` are capped at 5 MB. Optional
browser session state is private under `data/browser/sessions/` and preserves
login between orderly runs. Browser navigation is restricted to the configured
origin; third-party SSO requires a manual handoff rather than arbitrary redirects.

**Review complete payload** captures the current form, visible page text, prior
filled steps, document hashes and a screenshot. The owner API creates a 15-minute
approval for that immutable snapshot. Any subsequent edit invalidates it. Only
when you intend to enable actual submissions, set `CP_ENABLE_BROWSER_SUBMIT=1`
before starting the API/worker. This setting alone does not create an approval.

The tool commits an attempt before clicking Submit and consumes the approval once.
A durable candidate/job intent blocks duplicate attempts across browser sessions.
An observed Workday thank-you element with nonempty text produces `submitted`;
missing confirmation or a click error produces `uncertain`, and automatic retry
is blocked. This is evidence from the browser, not an employer-side guarantee.
Reconciliation of uncertain attempts is manual in this implementation.

The browser panel exposes explicit user-driven form filling. It does not silently
turn unknown live-job eligibility into approval, and does not automatically map
all arbitrary employer questions to model answers. The analyst/writer's existing
live-evidence handoffs remain in force. The manual draft preparation API now also
uses the independent reviewer before creating a mock application.

## API and MCP

All browser API endpoints inherit the existing owner authentication and cross-origin
mutation controls:

- `POST /api/browser/open`: run_id, url → opaque session and inspected form.
- `/start`, `/inspect`, `/advance`, `/prepare`, `/close`: run_id, session_id.
- `/fill`: run_id, session_id, schema_hash, explicit answers keyed by inspected field.
- `/documents/upload`: run_id, filename, content_base64 → document artifact reference.
- `/documents`: run_id, relative_path under data/documents → registered artifact.
- `/upload`: run_id, session_id, schema_hash, field_key, artifact_ref.
- `/approve`: run_id, snapshot_ref → owner approval ID.
- `/submit`: run_id, session_id, approval_id → submitted or uncertain outcome.

`python -m careerpilot.mcp_servers.forms` exposes browser capabilities through
stdio MCP. Use `FormsClient` from `careerpilot.mcp_client` as an async context
manager for the entire workflow: a new process per call would lose the browser
session. Tools include open_session, start_application, inspect_form, fill_fields,
read_back_fields, upload_resume, advance_form, prepare_application,
submit_application and close_session. **MCP has no approval-creation tool.** The
owner approves a returned snapshot through the authenticated API while the tool
connection remains open. API and MCP sessions share durable approval records via
the same CP_DATABASE_URL; their live browser session registries are separate.
The worker receives only browser/database configuration, never provider keys.

## Controlled demonstration and verification

```bash
PLAYWRIGHT_BROWSERS_PATH="$PWD/data/playwright" \
  .venv-browser/bin/python -m scripts.browser_demo
PLAYWRIGHT_BROWSERS_PATH="$PWD/data/playwright" \
  .venv-browser/bin/python -m pytest -q
```

The demo starts a loopback Workday-style form and uses a real persistent Forms
MCP connection and Chromium to inspect, fill, upload, advance, prepare, approve
and submit exactly once. No employer is contacted. It saves tool outputs,
blackboard artifacts, events, report and screenshots under
`data/agent-evaluations/browser/` and `data/browser/`. Costs and token usage are
null because no model is involved. Live Workday login/fill/submission has not
been verified; controlled browser automation and a live read-only discovery
search have been verified separately.

The implementation uses the approaches reviewed in
[JobSpy](https://github.com/speedyapply/JobSpy),
[AutoApply](https://github.com/AbhishekMandapmalvi/AutoApply), and
[Workday_Auto](https://github.com/ajithchandraapplywizz/Workday_Auto).
No external application-bot code was copied into CareerPilot.

Final validation: **102 passed, one skipped** in the control/browser environment. This includes actual UI → authenticated API → browser → controlled portal verification. The recorded Forms MCP demo is `data/agent-evaluations/browser/d37298e4127e48aeafef54f7a8284081/report.json`; it produced exactly one mock receipt in 1.97 seconds. The read-only JobSpy run is `data/agent-evaluations/discovery/67e5103f4f7942489b126e3a39f7c1bc/report.json`. See `data/agent-evaluations/discovery-browser-validation.json` for the combined summary. No employer submission was performed.
