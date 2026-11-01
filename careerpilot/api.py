import asyncio
import contextlib
import hmac
import logging
import os
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StrictStr
from sqlalchemy import text
from .contracts import (RunRequest, ApprovalRequest, EditRequest, CareerPilotReport,
                        MatchBatch, AgentRequest, Draft)
from .discovery import DiscoveryRunRequest
from .store import Store, Conflict
from .mcp_client import call_tool
from .security import BodyLimitMiddleware, validate_production

STATIC = Path(__file__).parent / "static"


class SessionRequest(BaseModel):
    token: StrictStr


class ResumeExtractRequest(BaseModel):
    content_base64: StrictStr


@asynccontextmanager
async def lifespan(app):
    validate_production("CP_API_TOKEN", "CP_SERVICE_TOKEN")
    store = Store()
    app.state.store = store
    from .browser.executor import BrowserExecutor
    app.state.browser = BrowserExecutor(store)
    store.recover()
    async def worker():
        from .agents.supervisor import run_workflow
        while True:
            run_id = store.claim()
            if run_id:
                try: await run_workflow(store,run_id)
                except Exception:
                    store.set_status(run_id, "failed", "Workflow failed; inspect service logs and retry.")
                    logging.exception("Workflow failed: %s",run_id)
            else:
                await asyncio.sleep(0.5)
    task = asyncio.create_task(worker())
    from .pool_service import background_loop
    pool_task = asyncio.create_task(background_loop(store,app.state.browser,call_tool))
    try:
        yield
    finally:
        pool_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await pool_task
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await app.state.browser.shutdown()
        store.engine.dispose()


app = FastAPI(title="CareerPilot",version="0.1.0",lifespan=lifespan,docs_url="/api/docs")


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method not in {"GET","HEAD","OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail":"Cross-origin mutation rejected"},status_code=403)
        if "application/json" not in request.headers.get("content-type", ""):
            return JSONResponse({"detail":"JSON body required"},status_code=415)
        try:
            content_length = int(request.headers.get("content-length", "0"))
        except ValueError:
            return JSONResponse({"detail":"Invalid Content-Length"},status_code=400)
        if content_length < 0:
            return JSONResponse({"detail":"Invalid Content-Length"},status_code=400)
        if content_length > 3_000_000:
            return JSONResponse({"detail":"Request too large"},status_code=413)
    expected = os.getenv("CP_API_TOKEN", "")
    if request.url.path.startswith("/api/") and request.url.path not in {"/api/session","/api/health","/api/ready"}:
        supplied = request.headers.get("authorization", "").removeprefix("Bearer ") or request.cookies.get("cp_session", "")
        if expected and not hmac.compare_digest(supplied,expected):
            return JSONResponse({"detail":"Sign in with your local access token"},status_code=401)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(BodyLimitMiddleware)


@app.exception_handler(Conflict)
async def conflict(request, exc):
    return JSONResponse({"detail":str(exc)},status_code=409)


@app.exception_handler(KeyError)
async def missing(request, exc):
    return JSONResponse({"detail":"Record not found"},status_code=404)


@app.get("/api/health")
def health():
    return {"status":"ok","version":"0.1.0","submission_target":"mock only"}


@app.get("/api/ready")
def ready(request: Request):
    try:
        with request.app.state.store.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ready"}


@app.post("/api/session")
async def session(body: SessionRequest, request: Request):
    expected = os.getenv("CP_API_TOKEN", "")
    if not hmac.compare_digest(body.token,expected):
        raise HTTPException(401,"Invalid access token")
    response = JSONResponse({"ok":True})
    response.set_cookie("cp_session",expected,httponly=True,secure=os.getenv("CP_ENV")=="production" or request.url.scheme=="https",samesite="strict",max_age=3600)
    return response


@app.get("/api/config")
def config():
    return {"version":"0.1.0","inference":os.getenv("CP_INFERENCE","fixture"),"frameworks":["Google ADK","CrewAI"],
            "messaging":"A2A 0.3 + shared blackboard","tools":"MCP stdio","submission":"mock only"}


@app.get("/api/runs")
def list_runs(request: Request):
    return request.app.state.store.list_runs()


@app.post("/api/runs",status_code=202)
def create_run(body: DiscoveryRunRequest, request: Request):
    store = request.app.state.store
    if body.source == "pool":
        raise HTTPException(422,"Pool runs are created by the backend collector")
    if body.source == "jobspy" and body.search is None:
        raise HTTPException(422,"Supply JobSpy search criteria")
    if body.source == "greenhouse" and not body.board:
        raise HTTPException(422,"Supply a Greenhouse board name")
    if sum(r["status"] in {"queued","running"} for r in store.list_runs()) >= 5:
        raise HTTPException(429,"Five runs are already active; wait for completion")
    return {"run_id":store.create_run(body.model_dump())}


@app.get("/api/runs/{run_id}")
def get_run(run_id: str, request: Request):
    store = request.app.state.store
    run = store.run(run_id)
    return {**run,"artifacts":store.artifact_list(run_id),"events":store.event_list(run_id),
            "applications":[a.model_dump() for a in store.application_list(run_id)]}


@app.post("/api/runs/{run_id}/retry",status_code=202)
def retry(run_id: str, request: Request):
    request.app.state.store.retry(run_id)
    return {"run_id":run_id,"status":"queued"}


@app.post("/api/runs/{run_id}/prepare/{job_id}")
async def prepare(run_id: str,job_id: str,request: Request):
    from .a2a_client import delegate
    store = request.app.state.store
    if store.run(run_id)["status"] != "completed": raise Conflict("Wait for the search to complete")
    from .application_workflow import prepare_actual_application
    async with request.app.state.browser.lock:
        return await prepare_actual_application(store,request.app.state.browser,run_id,job_id)


@app.get("/api/runs/{run_id}/report",response_model=CareerPilotReport)
def report(run_id: str,request: Request):
    store = request.app.state.store
    run = store.run(run_id)
    value = store.get_kind(run_id,"matches")
    recorded_events = store.event_list(run_id)
    inference = next((e["detail"]["inference"] for e in reversed(recorded_events) if "inference" in e["detail"]), "not_executed")
    return CareerPilotReport(run_id=run_id,status=run["status"],inference=inference,
        matches=MatchBatch.model_validate(value[0]).matches if value else [],applications=store.application_list(run_id),
        events=recorded_events,limitations=["Single-user prototype; all submissions go to the mock ledger.",
        "Fixture inference has no external LLM cost; model inference costs are not yet metered.","Live listings require manual verification of structured requirements."])


@app.patch("/api/applications/{app_id}")
def edit(app_id: str,body: EditRequest,request: Request):
    return request.app.state.store.edit(app_id,body.version,body.answer)


@app.post("/api/applications/{app_id}/approve")
def approve(app_id: str,body: ApprovalRequest,request: Request):
    return request.app.state.store.approve(app_id,body.version,body.payload_hash)


@app.post("/api/applications/{app_id}/submit")
def submit(app_id: str,body: ApprovalRequest,request: Request):
    return request.app.state.store.submit_mock(app_id,body.version,body.payload_hash)


@app.post("/api/resume/extract")
async def extract(body: ResumeExtractRequest):
    try: return await call_tool("documents","extract_pdf_text",{"content_base64":body.content_base64})
    except Exception: raise HTTPException(422,"PDF extraction failed. Use an unencrypted PDF under 2 MiB and 20 pages.")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")

from .browser.api import router as browser_router
app.include_router(browser_router)

app.mount("/static",StaticFiles(directory=STATIC),name="static")


from .pool_service import WorkspaceSettings
from .job_pool import JobPool


@app.put('/api/workspace')
def save_workspace(body: WorkspaceSettings, request: Request):
    JobPool(request.app.state.store).save_workspace(body.model_dump())
    return {'status':'saved','collection':'scheduled' if body.collection_enabled else 'paused'}


@app.get('/api/workspace')
def get_workspace(request: Request):
    return JobPool(request.app.state.store).settings()


@app.get('/api/offers')
def get_offers(request: Request):
    pool=JobPool(request.app.state.store)
    return {'offers':pool.list(),'applications':pool.applications()}
