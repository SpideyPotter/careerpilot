"""Stateful stdio Forms MCP. Keep one MCP connection for the full browser session.

Approval creation is intentionally absent: use the authenticated owner API.
"""
from contextlib import asynccontextmanager
from mcp.server.fastmcp import FastMCP
from careerpilot.browser.executor import BrowserExecutor
from careerpilot.store import Store

store = None
executor = None


@asynccontextmanager
async def lifespan(server):
    global store, executor
    store = Store()
    executor = BrowserExecutor(store)
    try:
        yield {}
    finally:
        await executor.shutdown()
        store.engine.dispose()


mcp = FastMCP('CareerPilot Forms', lifespan=lifespan)


async def invoke(method, *args):
    async with executor.lock:
        return await getattr(executor,method)(*args)


@mcp.tool()
async def open_session(run_id: str, url: str) -> dict:
    return await invoke('open',run_id,url)


@mcp.tool()
async def inspect_form(run_id: str, session_id: str) -> dict:
    return await invoke('inspect',run_id,session_id)


@mcp.tool()
async def fill_fields(run_id: str, session_id: str, schema_hash: str, answers: dict) -> dict:
    return await invoke('fill',run_id,session_id,schema_hash,answers)


@mcp.tool()
async def read_back_fields(run_id: str, session_id: str) -> dict:
    return await invoke('inspect',run_id,session_id)


@mcp.tool()
async def upload_resume(run_id: str, session_id: str, schema_hash: str, field_key: str, artifact_ref: dict) -> dict:
    return await invoke('upload',run_id,session_id,schema_hash,field_key,artifact_ref)


@mcp.tool()
async def advance_form(run_id: str, session_id: str) -> dict:
    return await invoke('advance',run_id,session_id)


@mcp.tool()
async def prepare_application(run_id: str, session_id: str) -> dict:
    return await invoke('prepare',run_id,session_id)


@mcp.tool()
async def submit_application(run_id: str, session_id: str, approval_id: str) -> dict:
    return await invoke('submit',run_id,session_id,approval_id)


@mcp.tool()
async def close_session(run_id: str, session_id: str) -> dict:
    await invoke('close',run_id,session_id)
    return {'status':'closed'}


@mcp.tool()
async def start_application(run_id: str, session_id: str) -> dict:
    return await invoke('start_application', run_id, session_id)


if __name__ == '__main__':
    mcp.run(transport='stdio')
