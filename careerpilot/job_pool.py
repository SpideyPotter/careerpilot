"""Durable offer pool. Missing search results never imply an expired job."""
import time
from sqlalchemy import MetaData, Table, Column, String, Float, JSON, insert, update, select
from sqlalchemy.exc import IntegrityError
from careerpilot.contracts import Job
from careerpilot.policy import digest

metadata=MetaData()
offers=Table('job_offers',metadata,Column('id',String,primary_key=True),Column('url',String,unique=True),
    Column('payload',JSON,nullable=False),Column('status',String,nullable=False),Column('first_seen',Float),
    Column('last_seen',Float),Column('verified_at',Float),Column('expires_at',Float))
workspace=Table('candidate_workspace',metadata,Column('id',String,primary_key=True),Column('payload',JSON),
    Column('updated',Float),Column('next_collection',Float),Column('lease_until',Float),Column('error',String))
queue=Table('application_queue',metadata,Column('id',String,primary_key=True),Column('run_id',String),
    Column('job_id',String),Column('status',String),Column('result',JSON),Column('created',Float))


class JobPool:
    def __init__(self,store):
        self.store=store;metadata.create_all(store.engine)

    def observe(self,jobs,now=None,ttl=86400):
        now=time.time() if now is None else now
        with self.store.engine.begin() as c:
            for job in jobs:
                values=dict(payload=job.model_dump(),status='active',last_seen=now,expires_at=now+ttl)
                old=c.execute(select(offers.c.id,offers.c.status).where(offers.c.url==job.url)).first()
                if old:
                    if old.status=='expired':values['status']='expired'
                    c.execute(update(offers).where(offers.c.id==old.id).values(**values))
                else:c.execute(insert(offers).values(id=digest(job.url),url=job.url,first_seen=now,**values))

    def list(self,status=None,now=None):
        now=time.time() if now is None else now
        with self.store.engine.begin() as c:
            c.execute(update(offers).where(offers.c.status=='active',offers.c.expires_at<now).values(status='stale'))
            statement=select(offers).order_by(offers.c.last_seen.desc()).limit(500)
            if status:statement=statement.where(offers.c.status==status)
            return [dict(row) for row in c.execute(statement).mappings()]

    def mark(self,url,status,now=None):
        if status not in {'active','expired','stale','unknown'}:raise ValueError('Invalid offer status')
        with self.store.engine.begin() as c:
            c.execute(update(offers).where(offers.c.url==url).values(status=status,verified_at=time.time() if now is None else now))

    def save_workspace(self,payload):
        now=time.time()
        with self.store.engine.begin() as c:
            values=dict(payload=payload,updated=now,next_collection=now,error=None)
            if c.execute(select(workspace.c.id).where(workspace.c.id=='owner')).first():
                c.execute(update(workspace).where(workspace.c.id=='owner').values(**values))
            else:c.execute(insert(workspace).values(id='owner',lease_until=0,**values))

    def settings(self):
        with self.store.engine.connect() as c:
            value=c.execute(select(workspace).where(workspace.c.id=='owner')).mappings().first()
            return dict(value) if value else None

    def claim_collection(self,now=None):
        now=time.time() if now is None else now
        with self.store.engine.begin() as c:
            result=c.execute(update(workspace).where(workspace.c.id=='owner',workspace.c.next_collection<=now,
                workspace.c.lease_until<=now).values(lease_until=now+300))
            return result.rowcount==1

    def finish_collection(self,interval,error=None):
        with self.store.engine.begin() as c:
            c.execute(update(workspace).where(workspace.c.id=='owner').values(next_collection=time.time()+interval,lease_until=0,error=error))

    def enqueue(self,run_id,job_id,candidate):
        key=digest([candidate.casefold(),job_id])
        try:
            with self.store.engine.begin() as c:
                c.execute(insert(queue).values(id=key,run_id=run_id,job_id=job_id,status='queued',created=time.time(),result={}))
        except IntegrityError:return False
        return True

    def pending(self):
        with self.store.engine.begin() as c:
            row=c.execute(select(queue).where(queue.c.status=='queued').order_by(queue.c.created).limit(1)).mappings().first()
            if not row:return None
            changed=c.execute(update(queue).where(queue.c.id==row['id'],queue.c.status=='queued').values(status='checking'))
            return dict(row) if changed.rowcount==1 else None

    def outcome(self,key,status,result):
        with self.store.engine.begin() as c:c.execute(update(queue).where(queue.c.id==key).values(status=status,result=result))

    def applications(self):
        with self.store.engine.connect() as c:return [dict(row) for row in c.execute(select(queue).order_by(queue.c.created.desc()).limit(100)).mappings()]
