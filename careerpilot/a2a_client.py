import os
import time
import uuid
import httpx
from a2a.types import SendMessageRequest, MessageSendParams, Message, Part, TextPart
from .contracts import AgentResult


class RemoteAgentError(ValueError):
    def __init__(self, detail):
        self.detail = detail
        super().__init__("Remote agent failed: " + detail.get("reason", "execution_failed"))


async def delegate(request, store):
    url = os.getenv("CP_RESEARCH_URL", "http://127.0.0.1:9001/")
    message = Message(role="user", message_id=uuid.uuid4().hex,
                      parts=[Part(root=TextPart(text=request.model_dump_json()))])
    rpc = SendMessageRequest(id=uuid.uuid4().hex, params=MessageSendParams(message=message))
    started = time.perf_counter()
    headers = {"authorization":"Bearer "+os.getenv("CP_SERVICE_TOKEN", ""), "x-careerpilot-run":request.run_id}
    async with httpx.AsyncClient(timeout=600 if request.operation == "rank" else 120, trust_env=False) as client:
        response = await client.post(url, json=rpc.model_dump(mode="json",by_alias=True), headers=headers)
        response.raise_for_status()
        data = response.json()
    result = data.get("result", {})
    if "error" in data or result.get("status",{}).get("state") != "completed":
        detail = {"reason": "remote_task_failed", "provider_error_code": None, "retryable": False}
        for artifact in result.get("artifacts", []):
            for part in artifact.get("parts", []):
                error = part.get("data", {}).get("careerpilot_error") if part.get("kind") == "data" else None
                if isinstance(error, dict):
                    # Preserve only server-classified fields; never echo remote free text.
                    from .model_config import safe_model_error
                    if error.get("reason") == "incomplete_assessment":
                        detail = {"reason": "incomplete_assessment", "retryable": True,
                                  "missing": error.get("missing"), "completed": error.get("completed")}
                        continue
                    code = error.get("provider_error_code")
                    failure = ValueError("Remote provider failure")
                    failure.code = code
                    detail = safe_model_error(failure)
                    wait = error.get("retry_after")
                    if isinstance(wait, (int, float)) and not isinstance(wait, bool) and 0 < wait <= 2 * 86400:
                        detail["retry_after"] = float(wait)
        store.log(request.run_id,"A2A",request.operation,"error", (time.perf_counter()-started)*1000, detail)
        raise RemoteAgentError(detail)
    for artifact in result.get("artifacts",[]):
        for part in artifact.get("parts",[]):
            if part.get("kind") == "data":
                parsed = AgentResult.model_validate(part["data"])
                store.resolve(request.run_id, parsed.output)
                store.log(request.run_id,"A2A",request.operation,"ok",(time.perf_counter()-started)*1000,
                          {"protocol_task_id":result["id"],"output_ref":parsed.output.id,"inference":parsed.inference})
                return parsed
    raise ValueError("A2A result contained no structured artifact")
