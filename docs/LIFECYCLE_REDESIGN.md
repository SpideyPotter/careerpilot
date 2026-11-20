# Lifecycle Redesign

Every user and job has a persistent lifecycle, independently progressing from discovery to confirmed submission.

## Delivery order

1. Reconcile Meraki's uncertain submission using employer or mailbox evidence.
2. Persist lifecycle transitions and recover work across restarts.
3. Release ranked batches independently and reuse valid role assessments.
4. Persist provider retries and pace shared model requests.
5. Complete Gmail verification and authenticated-browser handoff.
6. Fill forms from verified profile and résumé evidence, grouping missing questions.
7. Show lifecycle history, next action, blockers, and receipt evidence for every role.
8. Extend supported forms to Greenhouse, SmartRecruiters, and Lever.

## States

Discovered, Ranking, Low fit, Needs information, Queued to fill, Signing in,
Sign-in required, Filling, Filled, Submitting, Submitted, Retry scheduled,
Submission unconfirmed, Unsupported form, Closed.

## Acceptance

Verify an actual employer-confirmed submission through CareerPilot with evidence
visible to the user. Preserve completed work, answers, owner isolation, and
duplicate-submission protection through errors and restarts. Use real job and
user data. An uncertain submission requires reconciliation before another attempt.

## Current verification

Meraki was ranked and filled by the application worker. A submission was attempted.
The confirmation detector timed out. Receipt remains unconfirmed.
Gmail OAuth and read access were verified. Automated email verification handoff
and receipt reconciliation remain unfinished.

## Implemented processing increments

- Independent ranking batches, owner-scoped reuse with configuration and evidence checks.
- Persisted ranking retries with increasing delay and bounded attempts.
- Shared Gemini request reservations across ranking and form planning.
- Read-only ranking resumes after process restart.
- Lifecycle projection covers current listings, including low fit and failed assessments.
- Applications filters and persisted queue transition history.
- Terminal submission states protected in the normal outcome path.
- Pre-queue lifecycle history (discovered, ranking, low fit, eligibility, unsupported,
  awaiting scheduling) is persisted under the same key the queue uses, so one role
  keeps one continuous history. The background loop records it every two minutes.
- Email-to-login handoff (`browser/email_verification.py`, `pool_service.employer_sign_in`):
  the worker signs in with saved credentials, or creates the employer account when
  auto-submit is enabled and Gmail is connected. It reads the employer's verification
  email from Gmail, accepts only links on the session's own origin or a code, and then
  resumes filling. If the email is late, the item waits for up to 30 minutes without
  blocking the worker and resumes when the message arrives.
- Greenhouse and Lever adapters: routing, react-select dropdowns with read-back,
  question text for unlabeled and grouped fields, submit controls, receipts, and
  posting-activity checks through their public APIs.
- SmartRecruiters returns a bot-block page to this server before any form loads.
  CareerPilot does not bypass it; those roles show "Apply from the job link".

## Verification status

- Unit tests: 154 passing, covering email parsing, Gmail polling, code entry, account-creation
  gating, history continuity, and adapter routing and scanning.
- Real employer pages, fill only with no submission: Razorpay (Greenhouse) and Palantir (Lever)
  opened, scanned, filled, and read back text and dropdown values. Activity checks returned
  active or expired correctly.
- Live service: restarted and recording pre-queue history for all current roles.

- Workday rate-limits Python's HTTP client (HTTP 429) on the job-status endpoint. When
  that check is inconclusive, CareerPilot checks again in its own Chromium browser
  (verified live: State Street active, unknown posting expired).
- Workday's sign-in button is covered by a `click_filter` overlay; the agent now clicks
  the overlay, as a person's click does. The `beecatcher` robot-trap field is never scanned.
- Live State Street run (2026-11-18): job check passed, the application opened, and saved
  sign-in was sent. Workday stayed on the sign-in form with no error message. The cause is
  not yet known; a silent bot check (`noCaptchaWrapper` is present) or a credential
  problem are possible. The live screen is visible in the application's sign-in handoff.

## Still required

- An employer-confirmed submission through the complete system. Auto-submit is off in the
  saved profile, and all currently ranked roles are below the fit threshold.
- A live run of the Gmail verification step against a real employer email.
- Meraki reconciliation, deferred by the user.
