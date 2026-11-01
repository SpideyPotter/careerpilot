"""Official A2A 0.3 SDK transport around the CrewAI service."""
import asyncio
import hmac
import os
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.apps import A2AStarletteApplication
from a2a.types import AgentCard, AgentCapabilities, AgentSkill, Part, DataPart
from a2a.utils import new_task, new_agent_text_message
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from .contracts import AgentRequest
from .model_config import load_model_environment, safe_model_error
load_model_environment()
from .agents.research import execute
from .store import Store
from .security import BodyLimitMiddleware, validate_production

validate_production("CP_SERVICE_TOKEN")


class ResearchExecutor(AgentExecutor):
    async def execute(self, context: RequestContext, event_queue: EventQueue):
        task = context.current_task or new_task(context.message)
        await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue, task.id, task.context_id)
        await updater.start_work()
        try:
            request = AgentRequest.model_validate_json(context.get_user_input())
            def run_research():
                store = Store()
                try:
                    return execute(request, store)
                finally:
                    store.engine.dispose()
            result = await asyncio.to_thread(run_research)
            await updater.add_artifact([Part(root=DataPart(data=result.model_dump()))], name="blackboard-result")
            await updater.complete()
        except Exception as exc:
            # Only typed classifications cross A2A, never raw provider messages.
            detail = safe_model_error(exc)
            await updater.add_artifact([Part(root=DataPart(data={"careerpilot_error": detail}))], name="execution-error")
            await updater.failed(new_agent_text_message("Research task failed; see the structured execution-error artifact."))

    async def cancel(self, context: RequestContext, event_queue: EventQueue):
        raise NotImplementedError("Cancellation is not advertised by this prototype")


card = AgentCard(name="CareerPilot Research", description="CrewAI ranking and evidence-grounded application preparation",
                 url=os.getenv("CP_RESEARCH_URL","http://127.0.0.1:9001/"), version="0.1.0",
                 default_input_modes=["application/json","text/plain"], default_output_modes=["application/json"],
                 capabilities=AgentCapabilities(streaming=False),
                 skills=[AgentSkill(id="rank",name="Rank jobs",description="Rank blackboard job artifacts against a verified profile",tags=["jobs","matching"]),
                         AgentSkill(id="draft",name="Draft application",description="Prepare a supported application from shared evidence",tags=["application"])])
app = A2AStarletteApplication(agent_card=card,
       http_handler=DefaultRequestHandler(agent_executor=ResearchExecutor(),task_store=InMemoryTaskStore())).build()


class ServiceAuth(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        expected = os.getenv("CP_SERVICE_TOKEN", "")
        if expected and not hmac.compare_digest(request.headers.get("authorization", ""), "Bearer " + expected):
            return JSONResponse({"error":"unauthorized"},status_code=401)
        return await call_next(request)

app.add_middleware(ServiceAuth)

app.add_middleware(BodyLimitMiddleware)
