# CareerPilot — Updated Problem Statement

Review date: 1 November 2026

## Problem

Job seekers repeatedly search fragmented job boards, compare requirements against their resumes and projects, and re-enter the same information into employer forms. Listings can be duplicated, stale or incomplete. Generic application automation can invent qualifications, overlook eligibility constraints, or submit information without meaningful review. A useful assistant must reduce this repetitive work while preserving factual accuracy, user control and an auditable record.

## Proposed solution

CareerPilot is a single-user, multi-agent career assistant built with Google ADK and CrewAI. The candidate uploads a PDF, reviews extracted information, confirms profile facts and saves job preferences. Backend services collect and retain job observations, assess resume and project evidence, and produce an explained shortlist. For a selected eligible job, the system inspects the actual application form, fills supported fields from verified facts and requests missing information. Submission requires explicit approval of the actual read-back payload. The system records a receipt or an uncertain outcome.

ADK coordinates execution and independent review; CrewAI performs fit assessment and constrained answer preparation. A2A connects the framework services, MCP exposes job, document and browser tools, and a durable blackboard preserves typed artifacts, evidence references and events.

## Changes from the original proposal

1. **Backend-first operation:** saved candidate data and preferences drive scheduled collection while services are running; the GUI need not remain open.
2. **Persistent job lifecycle:** offers retain first/last-seen history, freshness and closure state; candidate/job queue keys prevent duplicate preparation.
3. **Evidence before application writing:** search produces a shortlist. It does not automatically create cover letters or motivation drafts. Answers are prepared only for questions found in an inspected form.
4. **Resume and project context:** PDF extraction prefills supported profile fields, but user confirmation remains mandatory before use as verified evidence.
5. **Concrete execution boundaries:** controlled browser automation exists, and a Workday adapter is implemented. Live employer login, filling and submission remain unverified. Unsupported controls and unknown requirements cause a handoff.

## Objectives and acceptance criteria

- Persist candidate preferences and job observations across restart; deduplicate URLs and exclude stale or explicitly closed offers from selection.
- Assess jobs using verified resume/project evidence, typed outputs and deterministic eligibility constraints; expose unknown requirements.
- Demonstrate ADK–CrewAI interoperability over A2A and tool execution through at least two MCP servers.
- Fill supported inspected fields, verify actual values, bind approval to payload and document hashes, and block duplicate or stale-authorized submissions.
- Preserve source-to-assessment-to-answer-to-approval-to-receipt provenance and distinguish failed, incomplete and uncertain outcomes.
- Complete the planned architecture/prompt comparison with labeled scenarios, measured latency and cost, then validate a cloud deployment.

## Research question

How do shared-blackboard coordination and orchestration patterns affect job-matching quality, application correctness, recovery, latency and cost in a heterogeneous CrewAI–ADK system?

## Current scope and limits

The implemented prototype is single-user and uses SQLite for tested persistence. Greenhouse and JobSpy provide discovery paths; source availability varies. PDF extraction is supported; general DOCX parsing and OCR are pending. Writer output uses constrained evidence-backed claims. Unknown live requirements require confirmation. Real unattended applications across arbitrary employers, production multi-tenancy, full distributed tracing, the four-configuration benchmark and cloud deployment are outside the demonstrated scope.

## Assessment alignment

The user-supplied eleven criteria require mandatory Blackboard context sharing plus an alternative messaging comparison; two external tools through MCP; Pydantic-validated structured final output; comparisons of suitable agentic patterns; callback monitoring; A2A interoperability; both CrewAI and ADK with no other agent framework; security and prompt/content variation; tracing and provenance; a labeled dataset with roughly 40 end-to-end runs, runtime/cost reporting and boxplots; and an executed cloud deployment. These remain the assessment targets; implemented components and pending comparison evidence are distinguished in the progress report.

## Evidence basis

This update reconciles README.md and CareerPilot_Architecture.md with docs/PRODUCT_WORKFLOW.md, BACKGROUND_JOB_POOL.md, APPLICATION_REVIEWER.md, DISCOVERY_AND_BROWSER.md and FIT_ANALYST.md. Older proposal/status statements are historical; implementation and verification are described separately in the accompanying work-in-progress report.
