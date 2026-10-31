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
        request = RunRequest.model_validate(store.run(run_id)["request"])
        saved_profile = store.get_kind(run_id, "profile")
        if not saved_profile:
            value = await call_tool("documents", "validate_profile", {"profile":request.profile.model_dump()}, store, run_id)
            profile = Profile.model_validate(value)
            profile_ref = store.put(run_id,"profile",profile.model_dump(),"ADK.profile")
        else:
            _, profile_ref = saved_profile
        saved_jobs = store.get_kind(run_id,"jobs")
        if not saved_jobs:
            sources = ["board_a","board_b"] if request.source == "fixtures" else ["greenhouse"]
            async def discover(source):
                value = await call_tool("jobs","search_jobs",{"source":source,"board":request.board},store,run_id)
                return JobBatch.model_validate(value)
            batches = await asyncio.gather(*(discover(s) for s in sources)) if request.architecture == "parallel" else [await discover(s) for s in sources]
            unique = {job.id:job for batch in batches for job in batch.jobs}
            jobs_ref = store.put(run_id,"jobs",JobBatch(jobs=list(unique.values())).model_dump(),"ADK.discovery",[profile_ref.id])
        else:
            _, jobs_ref = saved_jobs
        result = await delegate(AgentRequest(run_id=run_id,operation="rank",inputs=[profile_ref,jobs_ref]),store)
        _, value = store.resolve(run_id,result.output)
        matches = MatchBatch.model_validate(value)
        # The prototype prepares the highest-scoring eligible fixture, never submits it.
        if request.source == "fixtures":
            selected = next((m for m in matches.matches if m.eligibility == "eligible"),None)
            if selected:
                draft_result = await delegate(AgentRequest(run_id=run_id,operation="draft",job_id=selected.job_id,
                                              inputs=[profile_ref,jobs_ref,result.output]),store)
                _, draft_value = store.resolve(run_id,draft_result.output)
                app = store.prepare(run_id,Draft.model_validate(draft_value))
                store.log(run_id,"ADK.application","prepared","ok",detail={"application_id":app.id,"submission":"requires review"})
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
