"""Authenticated API operations; only this boundary exposes approval creation."""
from fastapi import APIRouter, Request, HTTPException
from pydantic import Field
from careerpilot.contracts import Contract, ArtifactRef
from .ledger import approve_snapshot
from careerpilot.security import require_run_owner

router = APIRouter(prefix='/api/browser')


class OpenRequest(Contract):
    run_id: str
    url: str = Field(max_length=2000)


class SessionRequest(Contract):
    run_id: str
    session_id: str


class FillRequest(SessionRequest):
    schema_hash: str
    answers: dict[str, str | bool]


class UploadRequest(SessionRequest):
    schema_hash: str
    field_key: str
    artifact_ref: ArtifactRef


class ApproveRequest(Contract):
    run_id: str
    snapshot_ref: ArtifactRef


class SubmitRequest(SessionRequest):
    approval_id: str


async def operation(request, method, run_id, *args):
    require_run_owner(request, run_id)
    executor = request.app.state.browser
    try:
        async with executor.lock:
            return await getattr(executor,method)(run_id, *args)
    except ValueError as exc:
        # Conflict is handled globally as a 409.
        from careerpilot.store import Conflict
        if isinstance(exc,Conflict):
            raise
        raise HTTPException(422,str(exc))


@router.post('/open')
async def open_browser(body: OpenRequest, request: Request):
    return await operation(request,'open',body.run_id,body.url)


@router.post('/inspect')
async def inspect(body: SessionRequest, request: Request):
    return await operation(request,'inspect',body.run_id,body.session_id)


@router.post('/continue')
async def continue_application(body: SessionRequest, request: Request):
    from careerpilot.application_workflow import get_application_job, official_destination
    from careerpilot.job_pool import JobPool
    from careerpilot.store import Conflict

    require_run_owner(request, body.run_id)
    store, browser = request.app.state.store, request.app.state.browser
    pool = JobPool(store)
    async with browser.lock:
        sid = body.session_id
        if browser.has_active_session(body.run_id, sid):
            form = await browser.inspect(body.run_id, sid)
        else:
            item = pool.waiting_session(body.run_id, sid, include_ready=True)
            if not item:
                raise Conflict('Refresh Applications to open the current session')
            if item['result'].get('parked'):
                raise Conflict('This application is waiting for answers. Reply under Needs your input.')
            job = get_application_job(store, body.run_id, job_id=item['job_id'])
            opened = await browser.open(body.run_id, official_destination(store, body.run_id, job))
            sid = opened['session_id']
            form = await browser.start_application(body.run_id, sid)
            ready = form['can_submit'] and not form['findings'] and not form.get('handoff')
            status = 'ready' if ready else 'needs_input'
            pool.outcome(item['id'], status, {**item['result'], 'session_id': sid, 'form': form})
        return {**form, 'session_id': sid}


@router.post('/fill')
async def fill(body: FillRequest, request: Request):
    return await operation(request,'fill',body.run_id,body.session_id,body.schema_hash,body.answers)


@router.post('/upload')
async def upload(body: UploadRequest, request: Request):
    result = await operation(request, 'upload', body.run_id, body.session_id, body.schema_hash,
                             body.field_key, body.artifact_ref.model_dump())
    from careerpilot.job_pool import JobPool
    JobPool(request.app.state.store).resume_session(body.run_id, body.session_id)
    return result


@router.post('/advance')
async def advance(body: SessionRequest, request: Request):
    return await operation(request,'advance',body.run_id,body.session_id)


@router.post('/prepare')
async def prepare(body: SessionRequest, request: Request):
    return await operation(request,'prepare',body.run_id,body.session_id)


@router.post('/approve')
def approve(body: ApproveRequest, request: Request):
    require_run_owner(request, body.run_id)
    return approve_snapshot(request.app.state.store,body.run_id,body.snapshot_ref)


@router.post('/submit')
async def submit(body: SubmitRequest, request: Request):
    return await operation(request,'submit',body.run_id,body.session_id,body.approval_id)


@router.post('/close')
async def close(body: SessionRequest, request: Request):
    await operation(request,'close',body.run_id,body.session_id)
    return {'status':'closed'}


@router.post('/start')
async def start(body: SessionRequest, request: Request):
    return await operation(request,'start_application',body.run_id,body.session_id)


class UploadDocumentRequest(Contract):
    run_id: str
    filename: str = Field(min_length=1,max_length=150)
    content_base64: str = Field(max_length=2_800_000)


@router.post('/documents/upload')
def upload_document(body: UploadDocumentRequest, request: Request):
    import base64
    import hashlib
    import re
    from pathlib import Path
    import uuid
    from .documents import register_document
    suffix=Path(body.filename).suffix.lower()
    if suffix not in {'.pdf','.docx'}:
        raise HTTPException(422,'Use PDF or DOCX')
    store=request.app.state.store
    require_run_owner(request, body.run_id)
    try:
        content=base64.b64decode(body.content_base64,validate=True)
    except ValueError:
        raise HTTPException(422,'Invalid document encoding')
    if not content or len(content)>2_000_000:
        raise HTTPException(422,'Document must be under 2 MB')
    root=Path('data/documents');root.mkdir(parents=True,exist_ok=True,mode=0o700)
    existing=store.get_kind(body.run_id,'browser-document:'+hashlib.sha256(content).hexdigest())
    if existing:
        return existing[1].model_dump()
    # Isolate uploads in random directories while retaining a recognizable filename
    # in the actual employer form and approval snapshot.
    name=re.sub(r'[^\w. -]','_',body.filename.replace('\\','/').split('/')[-1])
    folder=root/uuid.uuid4().hex;folder.mkdir(mode=0o700)
    path=folder/name;path.write_bytes(content);path.chmod(0o600)
    return register_document(store,body.run_id,str(path.relative_to(root))).model_dump()
