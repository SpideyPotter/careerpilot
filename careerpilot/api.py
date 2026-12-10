import asyncio
import contextlib
import logging
import os
from pathlib import Path
from typing import Literal
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictStr
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool
from . import accounts, form_memory
from .contracts import (ApprovalRequest, EditRequest, CareerPilotReport, MatchBatch, Profile)
from .store import Store, Conflict, run_owners
from .mcp_client import call_tool
from .security import BodyLimitMiddleware, validate_production, require_run_owner

STATIC = Path(__file__).parent / "static"
LOCAL_ADDRESSES = {"127.0.0.1", "::1", "localhost"}


def local_owner(store):
    from .job_pool import workspace

    with store.engine.connect() as connection:
        owners = set(connection.scalars(select(workspace.c.id)))
        owners.update(connection.scalars(select(run_owners.c.user_id).distinct()))
        if not owners:
            owners.update(connection.scalars(select(accounts.users.c.id)))
    if len(owners) > 1:
        raise RuntimeError("Personal mode needs a database with just one workspace owner. Use a separate database or export your workspace first.")
    return next(iter(owners), "local-owner")


class SessionRequest(BaseModel):
    email: StrictStr = Field(min_length=3, max_length=254)
    password: StrictStr = Field(min_length=1, max_length=256)


class ResumeExtractRequest(BaseModel):
    content_base64: StrictStr


@asynccontextmanager
async def lifespan(app):
    validate_production("CP_SERVICE_TOKEN")
    store = Store()
    app.state.store = store
    accounts.metadata.create_all(store.engine)
    form_memory.metadata.create_all(store.engine)
    from .employer_credentials import metadata as employer_credentials_metadata
    employer_credentials_metadata.create_all(store.engine)
    JobPool(store)
    app.state.local_owner = None
    if os.getenv("CP_PERSONAL_WORKSPACE") == "1":
        app.state.local_owner = store.local_owner = local_owner(store)
    from .browser.executor import BrowserExecutor
    app.state.browser = BrowserExecutor(store)
    store.recover()
    async def worker():
        from .agents.supervisor import run_workflow
        from .ranking_retry import release_due, schedule
        from .model_config import safe_model_error
        while True:
            release_due(store)
            run_id = store.claim()
            if run_id:
                try: await run_workflow(store,run_id)
                except Exception as exc:
                    detail = getattr(exc, 'detail', None) or safe_model_error(exc)
                    if not schedule(store, run_id, detail):
                        store.set_status(run_id, "failed", "Workflow failed; inspect service logs and retry.")
                    logging.warning("Workflow interrupted: %s (%s)",run_id,detail.get('reason',type(exc).__name__))
            else:
                await asyncio.sleep(0.5)
    task = asyncio.create_task(worker())
    from .pool_service import background_loop
    pool_task = asyncio.create_task(background_loop(store,app.state.browser))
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
    owner = getattr(request.app.state, "local_owner", None)
    if owner is not None:
        if not request.client or request.client.host not in LOCAL_ADDRESSES or request.url.hostname not in LOCAL_ADDRESSES:
            return JSONResponse({"detail": "The personal workspace is available on loopback only."}, status_code=403)
        if request.url.path in {"/api/accounts", "/api/logout"} or (
            request.url.path == "/api/session" and request.method != "GET"
        ):
            return JSONResponse({"detail": "Record not found"}, status_code=404)
        request.state.user_id = owner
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
    path = request.url.path
    if path.startswith("/api/") and owner is None:
        public = (
            (request.method == "GET" and path in {"/api/health", "/api/ready", "/api/offers"})
            or (request.method == "GET" and path.startswith("/api/offers/") and path.endswith("/description"))
            or (request.method == "POST" and path in {"/api/session", "/api/accounts", "/api/logout"})
        )
        token = request.cookies.get(accounts.SESSION_COOKIE)
        request.state.user_id = None
        if token and path not in {"/api/health", "/api/ready"}:
            request.state.user_id = await run_in_threadpool(
                accounts.session_user, request.app.state.store.engine, token,
            )
        if not public and request.state.user_id is None:
            return JSONResponse({"detail": "Sign in to access your workspace"}, status_code=401,
                                headers={"Cache-Control": "no-store"})
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(BodyLimitMiddleware)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    if request.url.path.startswith("/api/notifications/") and request.url.path.endswith("/login-handoff"):
        return JSONResponse({"detail": "Invalid employer browser input."}, status_code=422)
    if request.url.path in {"/api/accounts", "/api/session"}:
        return JSONResponse({"detail": "Enter an email and a password of up to 256 characters."}, status_code=422)
    return await request_validation_exception_handler(request, exc)


@app.exception_handler(Conflict)
async def conflict(request, exc):
    return JSONResponse({"detail":str(exc)},status_code=409)


@app.exception_handler(KeyError)
async def missing(request, exc):
    return JSONResponse({"detail":"Record not found"},status_code=404)


@app.get("/api/health")
def health():
    return {"status":"ok","version":"0.1.0",
            "browser_submission_enabled":os.getenv('CP_ENABLE_BROWSER_SUBMIT')=='1',
            "submission_target":"approval-gated browser" if os.getenv('CP_ENABLE_BROWSER_SUBMIT')=='1' else "preparation only"}


@app.get("/api/ready")
def ready(request: Request):
    try:
        with request.app.state.store.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ready"}


@app.post("/api/accounts", status_code=201)
def register_account(body: SessionRequest, request: Request):
    try:
        with request.app.state.store.engine.begin() as connection:
            accounts.create_account(connection, body.email, body.password)
    except IntegrityError:
        raise HTTPException(409, "An account already exists. Sign in instead.") from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return {"ok": True}


@app.post("/api/session")
def session(body: SessionRequest, request: Request):
    token = accounts.authenticate(request.app.state.store.engine, body.email, body.password,
                                  request.cookies.get(accounts.SESSION_COOKIE))
    if not token:
        raise HTTPException(401, "Sign-in failed. Check your credentials or try again shortly.")
    response = JSONResponse({"ok": True})
    response.set_cookie(accounts.SESSION_COOKIE, token, httponly=True,
                        secure=os.getenv("CP_ENV") == "production" or request.url.scheme == "https",
                        samesite="lax", max_age=accounts.SESSION_SECONDS)
    return response


@app.get("/api/session")
def session_status(request: Request):
    if getattr(request.app.state, "local_owner", None) is not None:
        return {"signed_in": True, "personal": True}
    response = JSONResponse({"signed_in": True})
    response.set_cookie(accounts.SESSION_COOKIE, request.cookies[accounts.SESSION_COOKIE], httponly=True,
                        secure=os.getenv("CP_ENV") == "production" or request.url.scheme == "https",
                        samesite="lax", max_age=accounts.SESSION_SECONDS)
    return response


@app.post("/api/logout")
def end_session(request: Request):
    accounts.logout(request.app.state.store.engine, request.cookies.get(accounts.SESSION_COOKIE))
    response = JSONResponse({"ok": True})
    response.delete_cookie(accounts.SESSION_COOKIE)
    return response


@app.get("/api/config")
def config():
    return {"version":"0.1.0","inference":os.getenv("CP_INFERENCE","fixture"),"frameworks":["Google ADK","CrewAI"],
            "messaging":"A2A 0.3 + shared blackboard","tools":"MCP stdio","submission":"mock only"}


@app.get("/api/runs")
def list_runs(request: Request, compact: bool = False):
    runs = request.app.state.store.list_runs(request.state.user_id)
    if compact:
        for run in runs:
            profile = run['request'].get('profile') or {}
            run['request'] = {'profile': {'role': profile.get('role'), 'locations': profile.get('locations', [])}}
    return runs


@app.post("/api/runs", status_code=202)
def assess_shared_jobs(request: Request, body: dict):
    if body:
        raise HTTPException(422, "Assessments use your saved profile and the shared live job pool")
    store = request.app.state.store
    user_id = request.state.user_id
    saved = JobPool(store).settings(user_id)
    if not saved:
        raise HTTPException(422, "Save your verified profile before requesting an assessment")
    return {"run_id": create_pool_assessment(store, user_id, WorkspaceSettings.model_validate(saved["payload"]))}


@app.get("/api/runs/{run_id}")
def get_run(run_id: str, request: Request, compact: bool = False):
    require_run_owner(request, run_id)
    store = request.app.state.store
    run = store.run(run_id)
    artifacts = store.artifact_list(run_id)
    events = store.event_list(run_id)
    if compact:
        artifacts = [item for item in artifacts if item['kind'] in {'jobs', 'matches', 'shortlist', 'official-postings'}]
        for item in artifacts:
            if item['kind'] == 'jobs':
                item['payload'] = {'jobs': [{**job, 'description': ''} for job in item['payload']['jobs']]}
        run = {key: value for key, value in run.items() if key != 'request'}
    return {**run,"artifacts":artifacts,"events":events,
            "applications":[a.model_dump() for a in store.application_list(run_id)]}


@app.post("/api/runs/{run_id}/retry",status_code=202)
def retry(run_id: str, request: Request):
    require_run_owner(request, run_id)
    request.app.state.store.retry(run_id)
    return {"run_id":run_id,"status":"queued"}


class RequirementsConfirmation(BaseModel):
    listing_version: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirmed: Literal[True]


@app.get("/api/runs/{run_id}/requirements/{job_id}")
def requirements(run_id: str, job_id: str, request: Request):
    require_run_owner(request, run_id)
    from .application_workflow import application_eligibility, can_review_requirements, get_application_job

    store = request.app.state.store
    job = get_application_job(store, run_id, job_id=job_id)
    match, version, confirmed = application_eligibility(store, run_id, job)
    profile = Profile.model_validate(store.get_kind(run_id, "profile")[0])
    postings = store.get_kind(run_id, "official-postings")
    destination = postings[0].get(job.id, {}).get("url") if postings else None
    return {"job": job.model_dump(), "eligibility": match.eligibility, "findings": match.reasons,
            "reviewable": can_review_requirements(match, job, profile),
            "listing_version": version, "confirmed": confirmed,
            "browser_supported": bool(destination and request.app.state.browser.supports(destination))}


@app.post("/api/runs/{run_id}/requirements/{job_id}")
def confirm_requirements(run_id: str, job_id: str, body: RequirementsConfirmation, request: Request):
    require_run_owner(request, run_id)
    from .application_workflow import application_eligibility, can_review_requirements, get_application_job, official_destination

    store = request.app.state.store
    if store.run(run_id)["status"] != "completed":
        raise Conflict("Wait for the assessment to complete")
    job = get_application_job(store, run_id, job_id=job_id)
    match, version, _ = application_eligibility(store, run_id, job)
    profile = Profile.model_validate(store.get_kind(run_id, "profile")[0])
    if version != body.listing_version or not can_review_requirements(match, job, profile):
        raise Conflict("This listing is no longer eligible for this review. Refresh the assessment.")
    destination = official_destination(store, run_id, job)
    status = JobPool(store).confirm_requirements(
        request.state.user_id, run_id, job.id, version, enqueue=request.app.state.browser.supports(destination),
    )
    return {"status": status}


@app.post("/api/runs/{run_id}/prepare/{job_id}")
async def prepare(run_id: str,job_id: str,request: Request):
    require_run_owner(request, run_id)
    store = request.app.state.store
    if store.run(run_id)["status"] != "completed": raise Conflict("Wait for the search to complete")
    from .application_workflow import prepare_actual_application
    async with request.app.state.browser.lock:
        return await prepare_actual_application(store,request.app.state.browser,run_id,job_id)


@app.get("/api/runs/{run_id}/report",response_model=CareerPilotReport)
def report(run_id: str,request: Request):
    require_run_owner(request, run_id)
    store = request.app.state.store
    run = store.run(run_id)
    value = store.get_kind(run_id,"matches")
    recorded_events = store.event_list(run_id)
    inference = next((e["detail"]["inference"] for e in reversed(recorded_events) if "inference" in e["detail"]), "not_executed")
    return CareerPilotReport(run_id=run_id,status=run["status"],inference=inference,
        matches=MatchBatch.model_validate(value[0]).matches if value else [],applications=store.application_list(run_id),
        events=recorded_events,limitations=["Browser submission is disabled by default and requires exact-payload approval when enabled.",
        "Fixture inference has no external LLM cost; model inference costs are not yet metered.","Live listings require manual verification of structured requirements.",
        "Legacy application submissions use a mock ledger; browser outcomes and receipts are recorded separately as artifacts."])


@app.patch("/api/applications/{app_id}")
def edit(app_id: str,body: EditRequest,request: Request):
    require_run_owner(request, request.app.state.store.application(app_id).run_id)
    return request.app.state.store.edit(app_id,body.version,body.answer)


@app.post("/api/applications/{app_id}/approve")
def approve(app_id: str,body: ApprovalRequest,request: Request):
    require_run_owner(request, request.app.state.store.application(app_id).run_id)
    return request.app.state.store.approve(app_id,body.version,body.payload_hash)


@app.post("/api/applications/{app_id}/submit")
def submit(app_id: str,body: ApprovalRequest,request: Request):
    require_run_owner(request, request.app.state.store.application(app_id).run_id)
    return request.app.state.store.submit_mock(app_id,body.version,body.payload_hash)


@app.post("/api/resume/extract")
async def extract(body: ResumeExtractRequest):
    try: return await call_tool("documents","extract_pdf_text",{"content_base64":body.content_base64})
    except Exception: raise HTTPException(422,"PDF extraction failed. Use an unencrypted PDF under 2 MiB and 20 pages.")


@app.get("/")
def index(request: Request):
    headers = {"Cache-Control": "no-store"}
    if getattr(request.app.state, "local_owner", None) is not None:
        return RedirectResponse("/workspace", headers=headers)
    user = accounts.session_user(request.app.state.store.engine, request.cookies.get(accounts.SESSION_COOKIE))
    if user:
        return RedirectResponse("/workspace", headers=headers)
    return FileResponse(STATIC / "landing.html", headers=headers)


@app.get("/workspace")
@app.get("/jobs")
def workspace_page():
    return FileResponse(STATIC / "index.html")

from .browser.api import router as browser_router
app.include_router(browser_router)
from .notification_api import router as notification_router
app.include_router(notification_router)

app.mount("/static",StaticFiles(directory=STATIC),name="static")


from .pool_service import WorkspaceSettings, create_pool_assessment
from .job_pool import JobPool


@app.get('/api/workspace/form-questions')
def learned_form_questions(request: Request):
    return {'questions': form_memory.onboarding_questions(request.app.state.store, request.state.user_id)}


@app.put('/api/workspace')
def save_workspace(body: WorkspaceSettings, request: Request):
    store = request.app.state.store
    data = body.model_dump(exclude={'learned_answers', 'resume_document'})
    pool = JobPool(store)
    previous = pool.settings(request.state.user_id)
    if previous and previous['payload'].get('resume_document'):
        data['resume_document'] = previous['payload']['resume_document']
    if body.resume_document is not None:
        import base64
        import hashlib
        import tempfile

        try:
            content = base64.b64decode(body.resume_document, validate=True)
        except ValueError:
            raise HTTPException(422, 'Invalid résumé encoding') from None
        if not content.startswith(b'%PDF-') or len(content) > 2_000_000:
            raise HTTPException(422, 'Use a PDF résumé under 2 MB')
        checksum = hashlib.sha256(content).hexdigest()
        folder = Path('data/documents') / request.state.user_id / checksum
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as file:
            file.write(content)
        Path(file.name).replace(folder / 'Resume.pdf')
        data['resume_document'] = checksum
    try:
        with store.engine.begin() as connection:
            form_memory.save_answers(store, request.state.user_id, body.learned_answers, connection=connection)
            pool.save_workspace(data, request.state.user_id, connection=connection)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return {'status':'saved','collection':'scheduled' if body.collection_enabled else 'paused'}


@app.get('/api/workspace')
def get_workspace(request: Request):
    return JobPool(request.app.state.store).settings(request.state.user_id)


@app.get('/api/offers')
def get_offers(request: Request, compact: bool = False):
    pool=JobPool(request.app.state.store)
    user_id = request.state.user_id
    offers = pool.public_offers(scope=pool.workspace_scope(user_id))
    applications = pool.applications(user_id) if user_id else []
    if user_id:
        applications.extend(eligibility_application_progress(pool, user_id, applications))
        from .lifecycle import role_progress
        applications.extend(role_progress(pool, user_id, offers, applications))
    if compact:
        for offer in offers:
            payload = offer['payload']
            offer['payload'] = {key: value for key, value in payload.items() if key != 'description'}
            offer['payload']['has_description'] = bool(payload.get('description'))
        for item in applications:
            result = item['result']
            item['result'] = {key: result[key] for key in (
                'session_id', 'parked', 'receipt_text', 'submitted_at', 'progress_message',
            ) if key in result}
    return {'offers': offers, 'applications': applications}


def eligibility_application_progress(pool, user_id, applications):
    """Show the status of roles that requested answers before entering the queue."""
    from .notifications import list_questions

    store = pool.store
    tracked = {}
    for notice in list_questions(store, user_id=user_id, open_only=False):
        context = notice['context']
        if notice['code'] == 'eligibility_answer_missing' and context.get('job_id'):
            tracked.setdefault(context['job_id'], notice)
    for item in applications:
        tracked.pop(item['job_id'], None)
    if not tracked:
        return []
    newest = {}
    first_notice = min(notice['created'] for notice in tracked.values())
    for run in store.list_runs(user_id):
        if run['created'] < first_notice:
            break
        saved = store.get_kind(run['id'], 'jobs')
        if not saved:
            continue
        for job in saved[0]['jobs']:
            if job['id'] in tracked and run['created'] >= tracked[job['id']]['updated']:
                newest.setdefault(job['id'], run)
        if len(newest) == len(tracked):
            break
    rows = []
    for job_id, notice in tracked.items():
        offer = pool.offer(notice['context'].get('url'))
        later = newest.get(job_id)
        status, message = 'awaiting_reassessment', 'Answer saved. Waiting for the next assessment.'
        if not offer or offer['status'] != 'active':
            status, message = 'listing_unavailable', 'The original listing is currently unavailable.'
        elif notice['status'] == 'open':
            status, message = 'eligibility_input', 'Answer the employer requirements under Needs your attention.'
        elif notice['status'] == 'acknowledged':
            status, message = 'eligibility_input', 'An employer requirement still needs an answer.'
        elif later and later['status'] == 'failed':
            retries = [event['detail'].get('reason') for event in store.event_list(later['id'])
                       if event['operation'] == 'rank.retry']
            status = 'assessment_failed'
            reason = {'provider_overloaded': 'Gemini was overloaded.',
                      'rate_limited': 'Gemini reached its request limit.'}.get(retries[-1] if retries else None)
            message = ('Answer saved. ' + reason + ' The application has not been queued.'
                       if reason else 'Answer saved. The reassessment failed before the application could be queued.')
        elif later and later['status'] in {'queued', 'running'}:
            status, message = 'reassessing', 'Checking your eligibility and fit.'
        elif later and later['status'] == 'completed':
            status, message = 'not_queued', 'Assessment complete. CareerPilot did not queue this application.'
        rows.append({'id': notice['id'], 'job_id': job_id, 'run_id': notice['run_id'], 'status': status,
                     'result': {'progress_message': message}})
    return rows


@app.get('/api/offers/{offer_id}/description')
def offer_description(offer_id: str, request: Request):
    pool = JobPool(request.app.state.store)
    return {'description': pool.public_description(offer_id, scope=pool.workspace_scope(request.state.user_id))}


from .email_connection import router as email_router
app.include_router(email_router)
