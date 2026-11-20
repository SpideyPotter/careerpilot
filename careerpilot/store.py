"""Durable blackboard shared by the ADK and CrewAI processes.

SQLite is a local convenience; the same SQLAlchemy tables run on PostgreSQL.
Artifacts are immutable. Application revisions use optimistic concurrency.
"""
import os
import time
import uuid
from pathlib import Path
from sqlalchemy import (create_engine, MetaData, Table, Column, String, Integer,
                        Float, JSON, UniqueConstraint, select, update, insert, event)
from sqlalchemy.exc import IntegrityError
from .contracts import ArtifactRef, Application, Draft
from .policy import digest

metadata = MetaData()
runs = Table("runs", metadata, Column("id", String, primary_key=True),
             Column("status", String, nullable=False), Column("request", JSON, nullable=False),
             Column("created", Float, nullable=False), Column("error", String))
run_owners = Table("run_owners", metadata,
                   Column("run_id", String, primary_key=True),
                   Column("user_id", String, nullable=False, index=True))
artifacts = Table("artifacts", metadata, Column("id", String, primary_key=True),
                  Column("run_id", String, nullable=False), Column("kind", String, nullable=False),
                  Column("version", Integer, nullable=False), Column("sha256", String, nullable=False),
                  Column("producer", String, nullable=False), Column("inputs", JSON, nullable=False),
                  Column("payload", JSON, nullable=False), Column("created", Float, nullable=False),
                  UniqueConstraint("run_id", "kind"))
events = Table("events", metadata, Column("id", String, primary_key=True),
               Column("run_id", String, nullable=False), Column("agent", String, nullable=False),
               Column("operation", String, nullable=False), Column("status", String, nullable=False),
               Column("duration_ms", Float, nullable=False), Column("detail", JSON, nullable=False),
               Column("created", Float, nullable=False))
applications = Table("applications", metadata, Column("id", String, primary_key=True),
                     Column("run_id", String, nullable=False), Column("job_id", String, nullable=False),
                     Column("status", String, nullable=False), Column("draft", JSON, nullable=False),
                     Column("payload_hash", String, nullable=False), Column("version", Integer, nullable=False),
                     Column("approved_hash", String), Column("approved_until", Float), Column("receipt", String),
                     UniqueConstraint("run_id", "job_id"))
receipts = Table("mock_receipts", metadata, Column("id", String, primary_key=True),
                 Column("candidate_job_key", String, nullable=False, unique=True),
                 Column("payload_hash", String, nullable=False), Column("created", Float, nullable=False))


class Conflict(ValueError):
    pass


class Store:
    def __init__(self, url=None):
        url = url or os.getenv("CP_DATABASE_URL", "sqlite:///data/careerpilot.db")
        if url.startswith("sqlite:///") and ":memory:" not in url:
            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(url, connect_args={"check_same_thread": False, "timeout":30} if url.startswith("sqlite") else {}, pool_pre_ping=True)
        if url.startswith("sqlite"):
            @event.listens_for(self.engine, "connect")
            def configure(dbapi, record):
                dbapi.execute("PRAGMA journal_mode=WAL")
                dbapi.execute("PRAGMA busy_timeout=30000")
        metadata.create_all(self.engine)

    def create_run(self, request, *, user_id=None, initial_artifacts=()):
        run_id = uuid.uuid4().hex
        with self.engine.begin() as c:
            c.execute(insert(runs).values(id=run_id, status="queued", request=request, created=time.time()))
            if user_id is not None:
                c.execute(insert(run_owners).values(run_id=run_id, user_id=user_id))
            for kind, payload, producer in initial_artifacts:
                c.execute(insert(artifacts).values(
                    id=uuid.uuid4().hex, run_id=run_id, kind=kind, version=1,
                    sha256=digest(payload), payload=payload, producer=producer, inputs=[], created=time.time(),
                ))
        self.log(run_id, "control", "run.created", "ok")
        return run_id

    def run(self, run_id):
        with self.engine.connect() as c:
            row = c.execute(select(runs).where(runs.c.id == run_id)).mappings().first()
            if not row: raise KeyError("Run not found")
            return dict(row)

    def owner_of(self, run_id):
        with self.engine.connect() as c:
            return c.execute(select(run_owners.c.user_id).where(run_owners.c.run_id == run_id)).scalar_one_or_none()

    def list_runs(self, user_id=None):
        statement = select(runs).order_by(runs.c.created.desc()).limit(50)
        if user_id is not None:
            statement = statement.join(run_owners, runs.c.id == run_owners.c.run_id).where(run_owners.c.user_id == user_id)
        with self.engine.connect() as c:
            return [dict(row) for row in c.execute(statement).mappings()]

    def claim(self):
        with self.engine.begin() as c:
            row = c.execute(select(runs.c.id).where(runs.c.status == "queued").order_by(runs.c.created).limit(1)).first()
            if not row: return None
            changed = c.execute(update(runs).where(runs.c.id == row.id, runs.c.status == "queued").values(status="running", error=None))
            return row.id if changed.rowcount == 1 else None

    def set_status(self, run_id, status, error=None):
        with self.engine.begin() as c:
            c.execute(update(runs).where(runs.c.id == run_id).values(status=status, error=error))

    def recover(self):
        # The single control worker can resume ranking from immutable artifacts.
        with self.engine.begin() as c:
            c.execute(update(runs).where(runs.c.status == "running").values(status="queued", error=None))

    def retry(self, run_id):
        with self.engine.begin() as c:
            result = c.execute(update(runs).where(runs.c.id == run_id, runs.c.status.in_(["failed", "interrupted"])).values(status="queued", error=None))
            if result.rowcount != 1: raise Conflict("Only failed or interrupted runs can be retried")

    def put(self, run_id, kind, payload, producer, inputs=()):
        self.run(run_id)
        content_hash = digest(payload)
        values = dict(id=uuid.uuid4().hex, run_id=run_id, kind=kind, version=1, sha256=content_hash,
                      producer=producer, inputs=list(inputs), payload=payload, created=time.time())
        try:
            with self.engine.begin() as c: c.execute(insert(artifacts).values(**values))
        except IntegrityError:
            old = self.get_kind(run_id, kind)
            if not old or old[1].sha256 != content_hash: raise Conflict("Immutable artifact already exists with different content")
            return old[1]
        self.log(run_id, producer, "blackboard.commit", "ok", detail={"kind":kind,"artifact_id":values["id"],"sha256":content_hash})
        return ArtifactRef(id=values["id"], version=1, sha256=content_hash)

    def get_kind(self, run_id, kind):
        with self.engine.connect() as c:
            r = c.execute(select(artifacts).where(artifacts.c.run_id == run_id, artifacts.c.kind == kind)).mappings().first()
            if not r: return None
            return r["payload"], ArtifactRef(id=r["id"], version=r["version"], sha256=r["sha256"])

    def resolve(self, run_id, ref):
        with self.engine.connect() as c:
            r = c.execute(select(artifacts).where(artifacts.c.run_id == run_id, artifacts.c.id == ref.id)).mappings().first()
            if not r or r["version"] != ref.version or r["sha256"] != ref.sha256 or digest(r["payload"]) != ref.sha256:
                raise Conflict("Artifact reference does not belong to this run or failed integrity validation")
            return r["kind"], r["payload"]

    def artifact_list(self, run_id):
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(select(artifacts).where(artifacts.c.run_id == run_id).order_by(artifacts.c.created)).mappings()]

    def log(self, run_id, agent, operation, status, duration_ms=0, detail=None):
        with self.engine.begin() as c:
            c.execute(insert(events).values(id=uuid.uuid4().hex, run_id=run_id, agent=agent, operation=operation,
                      status=status, duration_ms=round(duration_ms, 2), detail=detail or {}, created=time.time()))

    def event_list(self, run_id):
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(select(events).where(events.c.run_id == run_id).order_by(events.c.created)).mappings()]

    def prepare(self, run_id, draft: Draft):
        values = dict(id=uuid.uuid4().hex, run_id=run_id, job_id=draft.job_id, status="awaiting_approval",
                      draft=draft.model_dump(), payload_hash=digest(draft.model_dump()), version=1)
        try:
            with self.engine.begin() as c: c.execute(insert(applications).values(**values))
        except IntegrityError:
            with self.engine.connect() as c:
                row = c.execute(select(applications.c.id).where(applications.c.run_id == run_id, applications.c.job_id == draft.job_id)).first()
                if not row: raise
                return self.application(row.id)
        return self.application(values["id"])

    def application(self, app_id):
        with self.engine.connect() as c:
            row = c.execute(select(applications).where(applications.c.id == app_id)).mappings().first()
            if not row: raise KeyError("Application not found")
            return Application.model_validate({k:v for k,v in row.items() if k != "approved_until"})

    def application_list(self, run_id):
        with self.engine.connect() as c:
            ids = c.execute(select(applications.c.id).where(applications.c.run_id == run_id)).scalars().all()
        return [self.application(i) for i in ids]

    def edit(self, app_id, version, answer):
        current = self.application(app_id)
        if current.status == "submitted": raise Conflict("Submitted applications are immutable")
        draft = current.draft.model_copy(update={"answer":answer})
        with self.engine.begin() as c:
            r = c.execute(update(applications).where(applications.c.id == app_id, applications.c.version == version,
                          applications.c.status != "submitted").values(draft=draft.model_dump(), payload_hash=digest(draft.model_dump()),
                          version=version+1, status="awaiting_approval", approved_hash=None, approved_until=None))
            if r.rowcount != 1: raise Conflict("Draft changed; reload before editing")
        self.log(current.run_id,"user","application.edited","ok",detail={"approval_invalidated":True})
        return self.application(app_id)

    def approve(self, app_id, version, payload_hash):
        with self.engine.begin() as c:
            r = c.execute(update(applications).where(applications.c.id == app_id, applications.c.version == version,
                          applications.c.payload_hash == payload_hash, applications.c.status == "awaiting_approval")
                          .values(status="approved", approved_hash=payload_hash, approved_until=time.time()+900, version=version+1))
            if r.rowcount != 1: raise Conflict("Approval must match the current draft and version")
        app = self.application(app_id)
        self.log(app.run_id,"user","application.approved","ok",detail={"hash":payload_hash})
        return app

    def submit_mock(self, app_id, version, payload_hash):
        current = self.application(app_id)
        if current.status == "submitted":
            if current.payload_hash != payload_hash: raise Conflict("Submitted payload differs")
            return current
        receipt_id = "mock-" + uuid.uuid4().hex
        try:
            with self.engine.begin() as c:
                changed = c.execute(update(applications).where(applications.c.id == app_id,
                    applications.c.version == version, applications.c.status == "approved",
                    applications.c.payload_hash == payload_hash, applications.c.approved_hash == payload_hash,
                    applications.c.approved_until > time.time()).values(status="submitted", receipt=receipt_id, version=version+1))
                if changed.rowcount != 1: raise Conflict("Current, unexpired approval is required")
                c.execute(insert(receipts).values(id=receipt_id, candidate_job_key=digest([current.draft.candidate_email.casefold(),current.job_id]),
                                                payload_hash=payload_hash, created=time.time()))
        except IntegrityError as exc:
            raise Conflict("This candidate already has a mock submission for this job") from exc
        self.log(current.run_id,"mock_executor","application.submitted","ok",detail={"receipt":receipt_id,"destination":"mock only"})
        return self.application(app_id)
