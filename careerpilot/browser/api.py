"""Authenticated API operations; only this boundary exposes approval creation."""
from fastapi import APIRouter, Request, HTTPException
from pydantic import Field
from careerpilot.contracts import Contract, ArtifactRef
from .ledger import approve_snapshot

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


async def operation(request, method, *args):
    executor = request.app.state.browser
    try:
        async with executor.lock:
            return await getattr(executor,method)(*args)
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


@router.post('/fill')
async def fill(body: FillRequest, request: Request):
    return await operation(request,'fill',body.run_id,body.session_id,body.schema_hash,body.answers)


@router.post('/upload')
async def upload(body: UploadRequest, request: Request):
    return await operation(request,'upload',body.run_id,body.session_id,body.schema_hash,body.field_key,body.artifact_ref.model_dump())


@router.post('/advance')
async def advance(body: SessionRequest, request: Request):
    return await operation(request,'advance',body.run_id,body.session_id)


@router.post('/prepare')
async def prepare(body: SessionRequest, request: Request):
    return await operation(request,'prepare',body.run_id,body.session_id)


@router.post('/approve')
def approve(body: ApproveRequest, request: Request):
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


class DocumentRequest(Contract):
    run_id: str
    relative_path: str


@router.post('/documents')
def register(body: DocumentRequest, request: Request):
    from .documents import register_document
    try:
        return register_document(request.app.state.store,body.run_id,body.relative_path).model_dump()
    except (ValueError,OSError):
        raise HTTPException(422,'Document registration failed; use a PDF/DOCX under data/documents')


class UploadDocumentRequest(Contract):
    run_id: str
    filename: str = Field(min_length=1,max_length=150)
    content_base64: str = Field(max_length=2_800_000)


@router.post('/documents/upload')
def upload_document(body: UploadDocumentRequest, request: Request):
    import base64
    from pathlib import Path
    import uuid
    from .documents import register_document
    suffix=Path(body.filename).suffix.lower()
    if suffix not in {'.pdf','.docx'}:
        raise HTTPException(422,'Use PDF or DOCX')
    request.app.state.store.run(body.run_id)
    try:
        content=base64.b64decode(body.content_base64,validate=True)
    except ValueError:
        raise HTTPException(422,'Invalid document encoding')
    if not content or len(content)>2_000_000:
        raise HTTPException(422,'Document must be under 2 MB')
    root=Path('data/documents');root.mkdir(parents=True,exist_ok=True,mode=0o700)
    path=root/(uuid.uuid4().hex+suffix);path.write_bytes(content);path.chmod(0o600)
    return register_document(request.app.state.store,body.run_id,path.name).model_dump()
