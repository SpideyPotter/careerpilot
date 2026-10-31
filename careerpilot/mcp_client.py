import asyncio
import json
import os
import sys
import time
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def call_tool(server, tool, arguments, store=None, run_id="system"):
    if server not in {"jobs", "documents"}: raise ValueError("Unknown MCP server")
    started = time.perf_counter()
    # Pass only process/runtime variables, never provider or application secrets.
    env = {k:v for k,v in os.environ.items() if k in {"PATH","HOME","PYTHONPATH","SYSTEMROOT","LANG","SSL_CERT_FILE","SSL_CERT_DIR"}}
    params = StdioServerParameters(command=sys.executable, args=["-m",f"careerpilot.mcp_servers.{server}"], env=env)
    try:
        async with asyncio.timeout(45):
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool, arguments)
                    if result.isError: raise ValueError("MCP tool rejected the request")
                    payload = result.structuredContent
                    if payload is None:
                        payload = json.loads(next(x.text for x in result.content if x.type == "text"))
        if store: store.log(run_id, f"mcp.{server}", tool, "ok", (time.perf_counter()-started)*1000)
        return payload
    except Exception:
        if store: store.log(run_id, f"mcp.{server}", tool, "error", (time.perf_counter()-started)*1000)
        raise
