"""CrewAI tasks, with explicit fixture inference for reproducible offline demos."""
import os
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
os.environ.setdefault("CREWAI_TELEMETRY_ENABLED", "false")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")
from crewai import Agent, Task, Crew, Process, BaseLLM, LLM
from careerpilot.contracts import AgentRequest, AgentResult
from careerpilot.store import Store


class FixtureLLM(BaseLLM):
    """No inference or network calls. Exercises CrewAI execution with known outputs."""
    response: str

    def call(self, messages, tools=None, callbacks=None, available_functions=None,
             from_task=None, from_agent=None, response_model=None):
        return self.response

    def supports_function_calling(self):
        return False

    def get_context_window_size(self):
        return 32000


def execute(request: AgentRequest, store: Store) -> AgentResult:
    mode = os.getenv("CP_INFERENCE", "fixture")
    if mode not in {"fixture", "model"}: raise ValueError("Invalid inference mode")
    if request.operation == "rank":
        from .fit_analyst import execute as execute_fit
        return AgentResult(output=execute_fit(request, store, mode), inference=mode)
    from .application_writer import execute as execute_writer
    return AgentResult(output=execute_writer(request, store, mode), inference=mode)
