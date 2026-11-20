"""ADK owns workflow execution; CrewAI is always invoked through A2A."""
import asyncio
import json
from typing import Any
from google.adk.agents import BaseAgent
from google.adk.events import Event
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from careerpilot.contracts import Profile, JobBatch, RunRequest, AgentRequest, MatchBatch, Draft
from careerpilot.mcp_client import call_tool
from careerpilot.a2a_client import delegate


class CareerSupervisor(BaseAgent):
    store: Any

    async def _run_async_impl(self, ctx):
        store = self.store
        run_id = ctx.session.id
        from careerpilot.discovery import DiscoveryRunRequest
        request = DiscoveryRunRequest.model_validate(store.run(run_id)["request"])
        saved_profile = store.get_kind(run_id, "profile")
        if not saved_profile:
            value = await call_tool("documents", "validate_profile", {"profile":request.profile.model_dump()}, store, run_id)
            profile = Profile.model_validate(value)
            profile_ref = store.put(run_id,"profile",profile.model_dump(),"ADK.profile")
        else:
            _, profile_ref = saved_profile
        saved_jobs = store.get_kind(run_id,"jobs")
        if not saved_jobs:
            sources = ["board_a","board_b"] if request.source == "fixtures" else [request.source]
            async def discover(source):
                if source == "jobspy":
                    if request.search is None:
                        raise ValueError("Supply JobSpy search criteria")
                    value = await call_tool("jobs", "search_jobspy", {"search": request.search.model_dump()}, store, run_id)
                    store.put(run_id,'discovery:jobspy',value,'mcp.jobs',[profile_ref.id])
                    if value.get('status') == 'failed':
                        raise ValueError('JobSpy sources failed; inspect discovery artifact')
                    value = {'jobs': value['jobs']}
                else:
                    value = await call_tool("jobs","search_jobs",{"source":source,"board":request.board},store,run_id)
                return JobBatch.model_validate(value)
            batches = await asyncio.gather(*(discover(s) for s in sources)) if request.architecture == "parallel" else [await discover(s) for s in sources]
            unique = {job.id:job for batch in batches for job in batch.jobs}
            jobs_ref = store.put(run_id,"jobs",JobBatch(jobs=list(unique.values())).model_dump(),"ADK.discovery",[profile_ref.id])
        else:
            _, jobs_ref = saved_jobs
        rank_inputs = [profile_ref,jobs_ref]
        if request.candidate_evidence is not None:
            if not request.candidate_evidence.verified:
                raise ValueError("Verify resume and project evidence before assessment")
            evidence_ref = store.put(run_id,"candidate-evidence",request.candidate_evidence.model_dump(),"user.verified")
            rank_inputs.append(evidence_ref)
        # Read-only ranking can safely retry a transient provider failure once.
        # Keep completed discovery artifacts, and never retry invalid evidence.
        from careerpilot.model_config import safe_model_error
        rank_request = AgentRequest(run_id=run_id,operation="rank",inputs=rank_inputs)
        for attempt in range(2):
            try:
                result = await delegate(rank_request,store)
                break
            except Exception as exc:
                detail = getattr(exc,"detail",None) or safe_model_error(exc)
                if attempt == 1 or not detail.get('retryable'):
                    raise
                store.log(run_id,'ADK.supervisor','rank.retry','started',detail={
                    'attempt':attempt+2,**detail})
                await asyncio.sleep(.5)
        _, value = store.resolve(run_id,result.output)
        matches = MatchBatch.model_validate(value)
        from careerpilot.application_workflow import has_automatic_fit, matches_automatic_application
        from careerpilot.browser.executor import BrowserExecutor
        from careerpilot.job_pool import JobPool
        from careerpilot.official_careers import find_official_postings

        jobs = JobBatch.model_validate(store.get_kind(run_id, "jobs")[0])
        by_id = {job.id: job for job in jobs.jobs}
        details = store.get_kind(run_id, "fit-details")
        role_scores = {entry["match"]["job_id"]: entry["score_components"]["role"] * 4
                       for entry in details[0]["matches"]} if details else {}
        evidence = request.candidate_evidence.model_dump() if request.candidate_evidence else None
        matching = [
            by_id[match.job_id] for match in matches.matches
            if matches_automatic_application(request.profile, by_id[match.job_id], match,
                                             role_scores.get(match.job_id, 0), evidence)
        ]
        saved_postings = store.get_kind(run_id, "official-postings")
        if saved_postings:
            postings = saved_postings[0]
        else:
            official = [job for job in jobs.jobs if not job.synthetic and job.source.startswith('official:')]
            postings = {job.id: {'status': 'official_posting_found', 'url': job.url} for job in official}
            postings.update(await find_official_postings([job for job in matching if job.id not in postings]))
        store.put(run_id, "official-postings", postings, "control.careers", [result.output.id])
        browser = BrowserExecutor(store)
        selected = [
            job.id for job in matching if postings.get(job.id, {}).get("url")
            and browser.supports(postings[job.id]["url"])
        ]
        store.put(run_id, "shortlist", {
            "job_ids": selected,
            "needs_review_job_ids": [],
        }, "ADK.supervisor", [result.output.id])
        owner = store.owner_of(run_id)
        if request.source == 'pool' and owner and not request.ranking_only:
            pool = JobPool(store)
            settings = pool.settings(owner)
            if (settings and settings['payload'].get('prepare_applications')
                    and settings['payload']['profile'] == request.profile.model_dump()):
                from careerpilot.notifications import ask_eligibility_questions

                for match in matches.matches:
                    job = by_id[match.job_id]
                    destination = postings.get(job.id, {}).get('url')
                    if (destination and browser.supports(destination)
                            and has_automatic_fit(request.profile, job, match, role_scores.get(job.id, 0))):
                        ask_eligibility_questions(store, run_id, job, evidence, destination)
                for job_id in selected:
                    pool.enqueue(run_id, job_id, request.profile.email)
        store.set_status(run_id,"completed")
        yield Event(author=self.name, content=types.Content(parts=[types.Part(text=json.dumps({"run_id":run_id,"status":"completed"}))]))


async def run_workflow(store, run_id):
    def before(callback_context):
        store.log(run_id,"ADK","before_agent_callback","started")
    def after(callback_context):
        store.log(run_id,"ADK","after_agent_callback","ok")
    agent = CareerSupervisor(name="careerpilot_supervisor",store=store,before_agent_callback=before,after_agent_callback=after)
    sessions = InMemorySessionService()
    await sessions.create_session(app_name="careerpilot",user_id="local-owner",session_id=run_id)
    runner = Runner(agent=agent,app_name="careerpilot",session_service=sessions)
    try:
        async for _ in runner.run_async(user_id="local-owner",session_id=run_id,new_message=types.Content(role="user",parts=[types.Part(text="Execute the verified search request.")])):
            pass
    except Exception as exc:
        store.set_status(run_id,"failed",f"{type(exc).__name__}: workflow failed; check the service logs and retry.")
        store.log(run_id,"ADK","workflow","error",detail={"error_type":type(exc).__name__})
        raise
