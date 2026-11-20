"""Durable user approvals and submission intents, separate from mock approvals."""
import time
import uuid
from sqlalchemy.exc import IntegrityError
from sqlalchemy import MetaData, Table, Column, String, Float, Boolean, delete, insert, update, select
from careerpilot.contracts import ArtifactRef
from careerpilot.store import Conflict

metadata = MetaData()
approvals = Table('browser_approvals', metadata,
    Column('id', String, primary_key=True), Column('run_id', String, nullable=False),
    Column('snapshot_id', String, nullable=False, unique=True), Column('payload_hash', String, nullable=False),
    Column('expires', Float, nullable=False), Column('consumed', Boolean, nullable=False))


def approve_snapshot(store, run_id, snapshot_ref: ArtifactRef, *, automatic=False):
    """Bind one submission to a reviewed snapshot or a saved automatic policy."""
    kind, payload = store.resolve(run_id, snapshot_ref)
    if not kind.startswith('browser-payload:') or payload.get('status') != 'awaiting_approval':
        raise Conflict('Only a complete browser payload can be approved')
    if time.time() - payload['created'] > 900:
        raise Conflict('Inspect the current form again before approval')
    metadata.create_all(store.engine)
    existing = None
    with store.engine.begin() as connection:
        existing = connection.execute(select(approvals).where(approvals.c.snapshot_id == snapshot_ref.id)).mappings().first()
        if existing:
            raise Conflict('This snapshot already has an approval; inspect again for a new approval')
        approval_id = uuid.uuid4().hex
        connection.execute(insert(approvals).values(id=approval_id, run_id=run_id,
            snapshot_id=snapshot_ref.id, payload_hash=snapshot_ref.sha256,
            expires=time.time()+900, consumed=False))
    store.log(run_id, 'auto-apply' if automatic else 'user', 'browser.approved', 'ok', detail={'snapshot_id': snapshot_ref.id})
    return {'approval_id': approval_id, 'snapshot_ref': snapshot_ref.model_dump()}


def consume_approval(store, run_id, approval_id, snapshot_ref):
    metadata.create_all(store.engine)
    with store.engine.begin() as connection:
        result = connection.execute(update(approvals).where(approvals.c.id == approval_id,
            approvals.c.run_id == run_id, approvals.c.snapshot_id == snapshot_ref.id,
            approvals.c.payload_hash == snapshot_ref.sha256, approvals.c.expires > time.time(),
            approvals.c.consumed.is_(False)).values(consumed=True))
        if result.rowcount != 1:
            raise Conflict('An unused, unexpired approval for this exact browser payload is required')


intents = Table('browser_submission_intents', metadata,
    Column('candidate_job_key', String, primary_key=True), Column('attempt_id', String, nullable=False),
    Column('created', Float, nullable=False))


def claim_submission(store, candidate_job_key, attempt_id):
    metadata.create_all(store.engine)
    try:
        with store.engine.begin() as connection:
            connection.execute(insert(intents).values(candidate_job_key=candidate_job_key,
                attempt_id=attempt_id, created=time.time()))
    except IntegrityError as exc:
        raise Conflict('An application attempt already exists for this candidate and job; reconcile its outcome') from exc


def release_submission(store, attempt_id):
    """Forget an attempt the employer's form provably rejected before sending, so it can be retried."""
    metadata.create_all(store.engine)
    with store.engine.begin() as connection:
        connection.execute(delete(intents).where(intents.c.attempt_id == attempt_id))
