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
        result = await delegate(AgentRequest(run_id=run_id,operation="rank",inputs=rank_inputs),store)
        _, value = store.resolve(run_id,result.output)
        matches = MatchBatch.model_validate(value)
        # Searching ends with a shortlist. Application work starts only after
        # explicit job selection and inspection of the actual employer form.
        store.put(run_id,"shortlist",{"job_ids":[m.job_id for m in matches.matches if m.eligibility=="eligible"],
            "needs_review_job_ids":[m.job_id for m in matches.matches if m.eligibility=="unknown"]},
            "ADK.supervisor",[result.output.id])
        if request.source == 'pool':
            from careerpilot.job_pool import JobPool
            pool = JobPool(store)
            settings = pool.settings()
            if settings and settings['payload'].get('prepare_applications') and settings['payload']['profile']==request.profile.model_dump():
                for match in matches.matches:
                    if match.eligibility == 'eligible':
                        pool.enqueue(run_id,match.job_id,request.profile.email)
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
