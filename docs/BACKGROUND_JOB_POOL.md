# Backend-first job collection

The GUI collects and updates candidate data. Discovery runs in the backend while
the API/control and CrewAI A2A services are running, even when the GUI is closed.

Save a verified profile, resume text, projects, education, experience, preferences
and reusable question/answer facts in the profile screen. Saving schedules the
collector; it does not execute a search in the HTTP request. Data is persisted and
restored when reopening the profile screen. Editing clears the verification checkbox.

## Lifecycle

1. The collector searches the configured JobSpy boards every 30 minutes by default.
2. Offers are upserted by application URL with first/last-seen timestamps.
3. A successful sighting refreshes a 24-hour freshness window. Old observations
   become stale and are excluded from selection. Search absence or failure never
   proves closure. Explicitly confirmed closed offers remain expired even if an
   old listing appears again. History is retained rather than silently deleted.
4. The active pool is snapshotted into a backend assessment run with verified
   resume and project evidence. Only eligible matches enter the application queue.
   Unknown live requirements still require verification; discovery is not eligibility.
5. Candidate/job queue keys prevent duplicate preparation. The application worker
   checks Workday canApply/posted immediately before opening the actual form.
   Closed jobs are excluded; unsupported ATS or ambiguous activity produces handoff.
6. The worker fills exact verified profile/answer mappings and surfaces missing
   fields in the GUI. It does not invent cover letters or motivation questions.
7. Owner approval remains bound to the actual filled payload. Activity is checked
   again before a real Workday submission. The existing kill switch remains enabled
   by default. Background collection does not authorize unattended submission.

The job pool, workspace settings, collector lease and application queue use separate
SQLAlchemy tables alongside the existing immutable blackboard. They survive a
service restart. This is still a single control-worker prototype; interrupted
browser sessions and uncertain submission outcomes need manual reconciliation.

## Configuration and API

`PUT /api/workspace` accepts WorkspaceSettings: profile, candidate_evidence, search,
collection_enabled, interval_seconds (300–86400; default 1800), prepare_applications.
The GUI derives default search keywords/location from the saved role/preferences.

- `GET /api/workspace`: saved candidate data and collector state.
- `GET /api/offers`: offer status/history and application queue/handoffs.
- collection_enabled=false pauses collection.
- prepare_applications=false retains collection and assessment without browser queuing.

Keep one API/control worker and the separate CrewAI A2A research service running.
Load local configuration with `--env-file .env` when using uvicorn. For model-backed
assessment set CP_INFERENCE=model in both services. No new provider is required.
JobSpy is installed in `.venv-browser`; browser employer origins and manual headed
login must be configured as described in DISCOVERY_AND_BROWSER.md.

Tests cover restart persistence, URL deduplication, freshness/expiry behavior,
source failures preserving stored offers, scheduling, pool assessment creation,
duplicate queues, API persistence of projects and required answers, and blocking
closed jobs before browser opening. Actual employer submission was not performed.
Live unattended applying across arbitrary ATS platforms is not claimed.

Final regression result: **111 passed, one skipped**. Recorded summary: `data/agent-evaluations/background-pool-validation.json`. This is implementation/control verification; no live unattended employer application was executed.

## Resume prefill

Uploading a PDF in the profile page now prefills name, email, skills, project
notes, education and experience details from locally extracted text. Target role
and preferred locations remain user preferences and are preserved. Experience
years are filled only when explicitly stated, not guessed by summing internship
dates. Upload clears confirmation; extracted fields must be reviewed before
saving. Parsing uses local rules, not a model request; scanned PDFs still need
text extraction/OCR support outside this path. Irregular layouts may need edits.

Verified in the running GUI with the supplied resume: all six supported field
groups populated, preferences preserved, confirmation cleared, no profile save
performed. Regression suite: 114 passed, one skipped. Evidence is saved under
`data/agent-evaluations/resume-prefill/`.
