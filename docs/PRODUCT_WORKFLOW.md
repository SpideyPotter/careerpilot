# CareerPilot product workflow

The product workflow is **search → assess resume and projects → shortlist → select
job → inspect actual employer form → fill verified facts → review → approved submission**.
Searching does not generate a motivation answer, cover letter or application draft.
A free-text answer is needed only if the inspected employer form actually asks for it.

## Implemented behavior

- `DiscoveryRunRequest.candidate_evidence` accepts verified resume text, projects,
  education, experience and confirmed facts without changing the shared wire contracts.
- The profile UI sends extracted resume text and user-entered project notes with
  the verified profile. The supervisor persists an immutable `candidate-evidence`
  artifact and passes its reference to the CrewAI fit analyst through A2A.
- The fit analyst sees resume and project evidence alongside the profile and job.
- Search finishes by committing a `shortlist`. It never invokes the writer as an
  automatic side effect, including for synthetic examples.
- Selecting **Inspect application** invokes `prepare_actual_application`. It checks
  the selected match before opening the browser. Unknown/ineligible matches produce
  an eligibility handoff. It then opens the actual destination and inspects the form.
- Exact full-name and email fields are mapped from verified profile facts. Other
  fields remain explicit inputs in the Browser application panel. Required unknown
  answers, login and unsupported controls cause handoff rather than invented content.
- The coordinator returns `needs_input` when no actual question schema exists. It
  does not manufacture a motivation question. The standalone synthetic evaluation
  runner explicitly registers its known controlled-form question for its demos.
- Existing browser read-back, attachment binding, approval, duplicate prevention,
  kill switch and uncertain-outcome controls remain applicable.

This is a project workflow change, not a real application performed on the user's
behalf. Automatic completion of every employer-specific question is not claimed.
Live discovery still preserves unknown requirements; this change does not bypass
eligibility verification. Legacy isolated writer/fixture components remain for
controlled evaluations and do not define the product's default search flow.

Validation: **106 tests passed, one skipped**, including search-without-drafting,
project evidence in fit prompts, eligibility handoff before browser opening,
actual-form mapping without speculative answers, and the UI/API/Chromium controlled
application flow. No real employer submission was performed.
