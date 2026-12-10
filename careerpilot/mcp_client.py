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
    allowed = {"PATH", "HOME", "PYTHONPATH", "SYSTEMROOT", "LANG", "SSL_CERT_FILE", "SSL_CERT_DIR"}
    if server == "jobs":
        allowed.update({"HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy"})
    env = {k: v for k, v in os.environ.items() if k in allowed}
    params = StdioServerParameters(command=sys.executable, args=["-m",f"careerpilot.mcp_servers.{server}"], env=env)
    try:
        async with asyncio.timeout(75):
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


class FormsClient:
    """A persistent MCP connection is required for scoped browser sessions."""
    async def __aenter__(self):
        from contextlib import AsyncExitStack
        self.stack = AsyncExitStack()
        # Provider keys are never propagated to a browser tool process.
        allowed = {'PATH','HOME','PYTHONPATH','SYSTEMROOT','LANG','SSL_CERT_FILE','SSL_CERT_DIR',
                   'CP_DATABASE_URL','CP_FORM_ALLOWED_ORIGINS','CP_ENABLE_BROWSER_SUBMIT','CP_BROWSER_HEADED',
                   'PLAYWRIGHT_BROWSERS_PATH','CP_FORM_TEST_MODE','CP_FORM_MOCK_ORIGIN'}
        env = {k:v for k,v in os.environ.items() if k in allowed}
        params = StdioServerParameters(command=sys.executable,args=['-m','careerpilot.mcp_servers.forms'],env=env)
        try:
            read,write = await self.stack.enter_async_context(stdio_client(params))
            self.session = await self.stack.enter_async_context(ClientSession(read,write))
            await self.session.initialize()
            return self
        except BaseException:
            await self.stack.aclose()
            raise

    async def call(self, tool, arguments):
        async with asyncio.timeout(60):
            result = await self.session.call_tool(tool,arguments)
        if result.isError:
            raise ValueError('Forms MCP rejected the operation')
        return result.structuredContent or json.loads(next(c.text for c in result.content if c.type=='text'))

    async def __aexit__(self, *args):
        await self.stack.aclose()
