# Live sources and application questions

The profile source selector accepts multiple sources. Indeed, LinkedIn and
Naukri still run through JobSpy. New profiles prioritize India: Indeed, Naukri,
Razorpay, Freshworks and Himalayas India are selected by default. Remotive, Jobicy
and Arbeitnow remain optional international feeds. All new adapters use public
read-only APIs without additional credentials. Existing source choices can be changed in Your
profile and take effect on the next scheduled collection after saving.

## India sources

- **Razorpay official careers** (`razorpay`): its published Greenhouse board at
  `razorpaysoftwareprivatelimited`. Only listings naming India or recognized Indian
  cities are retained. Bengaluru/Bangalore and Gurugram/Gurgaon aliases work for
  city filtering; original employer location text is preserved. Overseas roles
  are excluded. Age filtering uses `first_published` when available, never
  `updated_at` as a substitute for publication. Keywords match titles.
- **Freshworks official careers** (`freshworks`): SmartRecruiters public postings
  with `country=in`. Matching listings get full descriptions and original posting
  links from their individual public detail endpoints. Foreign/inactive postings
  are rejected. A detail failure remains a source error rather than creating a
  guessed apply link. Keywords match titles.
- **Himalayas India** (`himalayas_india`): its documented search API with
  `country=India` and `exclude_worldwide=true`. The adapter also verifies that each
  returned listing explicitly includes India and has not expired. Worldwide-only
  or US-only results are rejected. It keeps the required attributed
  `applicationLink`; it does not substitute an ATS link. This is a remote feed,
  while the two company sources also include onsite/hybrid roles.

These are two employer career sources and one India-filtered remote board, not
three additional general Indian job boards. All retain unknown skill/experience
requirements, so their presence does not authorize automatic applications.
Responses and individual Freshworks details cache for one hour. The Himalayas
cache is keyed by its search parameters. Pages/results are bounded.

Official references: [Razorpay careers](https://razorpay.com/careers/),
[Freshworks careers](https://www.freshworks.com/company/careers/),
[Greenhouse public jobs API](https://docs.greenhouse.io/job-board.html),
[SmartRecruiters Posting API](https://developers.smartrecruiters.com/docs/posting-api),
[Himalayas API](https://himalayas.app/docs/remote-jobs-api).

Live verification on 10 November 2026 through the actual Jobs MCP transport,
using `engineer`, location `India`, a 30-day age window and up to 30 results:

| Source | Returned real matches | Example |
| --- | ---: | --- |
| Razorpay | 2 | Engineering Manager — Bengaluru |
| Freshworks | 4 | Lead - Solution Engineer — Chennai |
| Himalayas India | 12 | Systems Engineer - 5G RAN NTN — India |

All three completed with no source errors. These are observed query results,
not complete vacancy totals, fresher counts, or a guarantee of user eligibility.
Evidence: `data/agent-evaluations/india-sources-20261110/live-mcp.json`.
Tests cover India/foreign filtering, city aliases, onsite-versus-remote behavior,
original publication age, detail failures, attributed links, expired jobs and
country/query-specific caching. Final regression: **142 passed, 1 skipped**.

## Other public feeds

- Remotive: https://remotive.com/api/remote-jobs — remote listings, geographic
  restrictions preserved. The public API delays listings by 24 hours. Feed data
  is cached for six hours, including across MCP process restarts. Failed requests
  also respect a six-hour cooldown. Original Remotive URLs and attribution remain.
- Jobicy: https://jobicy.com/api/jobs — remote listings from the latest page,
  retaining geographic restrictions and original Jobicy links. Cached one hour.
- Arbeitnow: https://www.arbeitnow.com/api/job-board-api — latest page, primarily
  Germany/Europe; remote and location filters apply. Cached one hour.

The API feeds fetch bounded pages, filter keywords/location/publication age
locally, and return at most the requested count per source. Results are real
listings (`synthetic=false`). Retrieval does not establish eligibility: structured
skills/experience remain unknown. An API listing is not a supported submission
adapter; automated employer forms remain limited to the existing Workday adapter.
One source failing does not discard another's successful results. Cached responses
are stored under `data/job-source-cache/`; they contain public listing data only.
Failures have a cooldown and are not relabeled as a successful empty result.

Provider documentation:

- [Remotive API and usage rules](https://github.com/remotive-com/remote-jobs-api)
- [Jobicy API](https://github.com/Jobicy/remote-jobs-api)
- [Arbeitnow API](https://www.arbeitnow.com/blog/job-board-api)

## Needs your attention

Application questions and failures now persist in a `user_notifications` SQLite/
PostgreSQL table and appear above the dashboard tabs. The page checks for new
notices every 15 seconds, and browser operations refresh them immediately.
No email, push service, or external messaging account is required.

- Missing required employer questions are quoted, with an inline answer form.
  Replies refresh the actual form, validate the field key/label/type, fill the
  answer, and check read-back before closing the question. Select answers use
  inspected option values; checkbox/radio replies must be Yes or No.
- Missing or failed resume uploads ask the owner to choose a PDF/DOCX in the
  Browser application panel. The notice survives reload. Successful read-back
  clears its upload notice; the attachment still participates in payload approval.
- Login/CAPTCHA/unsupported controls ask for manual review. Passwords are never
  accepted through the question response endpoint.
- Uncertain submission explicitly asks the owner to check employer confirmation.
  The executor remains terminal/uncertain; answering or dismissing a notice does
  not authorize or retry submission.
- Background preparation failures and unverifiable job activity also raise owner
  questions linked to the original listing. Confirmed closed jobs are excluded.

`GET /api/notifications` returns pending questions. `POST
/api/notifications/{id}/answer` accepts `{ "answer": "..." }` for supported missing
fields, and `/acknowledge` dismisses a notice without changing submission state.
These routes inherit the dashboard's authentication and origin checks. Notices
store question labels and context, not raw exception messages or credentials.
Browser sessions remain process-local: after a restart, open the employer form
again rather than treating an old question as an active session.

## Verification

Direct live retrieval on 10 November 2026 returned 13 Remotive listings, 100
Jobicy listings and 300 Arbeitnow listings in the bounded API responses. Filtered
smoke queries yielded 6, 10 and 10 real matches respectively (remote engineer for
the first two, Berlin engineer for Arbeitnow, 30-day window). These counts are a
single observed sample, not guaranteed coverage. Evidence:
`data/agent-evaluations/live-sources-20261110/report.json`.

The integrated real Jobs MCP call also completed without source errors: 6
Remotive, 10 Jobicy and 5 Arbeitnow matches for the remote engineer query.
The restarted dashboard restored all three enabled new sources, with no browser
errors. Evidence: `data/agent-evaluations/live-sources-20261110/integration.json`.

Unit tests cover source normalization, age/location filtering, bad URLs,
cache/cooldown behavior, cross-source deduplication and partial failure, persistent
questions, inline replies, stale forms, manual-only cases and uncertain receipts.
The actual Chromium UI test injects an upload conflict, reloads the dashboard,
opens the persistent notice, uploads a resume successfully and finishes the
controlled approval/receipt flow. No real employer submission was performed.
Final regression including India adapters: **142 passed, 1 skipped**;
fixture protocol/browser smoke: **PASS**.
