"""Durable offer pool. Missing search results never imply an expired job."""
import time
import uuid
from sqlalchemy import MetaData, Table, Column, String, Float, JSON, insert, update, select, case, or_, delete
from sqlalchemy.exc import IntegrityError
from careerpilot.contracts import Job
from careerpilot.policy import digest
from careerpilot.store import run_owners

metadata=MetaData()
offers=Table('job_offers',metadata,Column('id',String,primary_key=True),Column('url',String,unique=True),
    Column('payload',JSON,nullable=False),Column('status',String,nullable=False),Column('first_seen',Float),
    Column('last_seen',Float),Column('verified_at',Float),Column('expires_at',Float))
search_offers = Table('search_offers', metadata,
    Column('scope', String, primary_key=True), Column('offer_id', String, primary_key=True),
    Column('expires_at', Float, nullable=False))


def search_scope(user_id, search):
    return digest([user_id, search.model_dump()])


def visible_offer(scope):
    official = offers.c.payload['source'].as_string().like('official:%')
    if scope is None:
        return official
    scoped = select(search_offers.c.offer_id).where(
        search_offers.c.scope == scope, search_offers.c.expires_at >= time.time(),
    )
    return or_(official, offers.c.id.in_(scoped))
workspace=Table('candidate_workspace',metadata,Column('id',String,primary_key=True),Column('payload',JSON),
    Column('updated',Float),Column('next_collection',Float),Column('lease_until',Float),Column('error',String))
search_checks=Table('shared_search_checks',metadata,Column('id',String,primary_key=True),
    Column('next_check',Float,nullable=False),Column('lease_until',Float,nullable=False))
confirmations=Table('application_requirement_confirmations',metadata,
    Column('id',String,primary_key=True),Column('user_id',String,nullable=False),
    Column('job_id',String,nullable=False),Column('listing_version',String,nullable=False),
    Column('run_id',String,nullable=False),Column('confirmed_at',Float,nullable=False))
queue=Table('application_queue',metadata,Column('id',String,primary_key=True),Column('run_id',String),
    Column('job_id',String),Column('status',String),Column('result',JSON),Column('created',Float))
history=Table('application_lifecycle_history',metadata,
    Column('id',String,primary_key=True),Column('application_id',String,nullable=False,index=True),
    Column('status',String,nullable=False),Column('created',Float,nullable=False))


def record_transition(connection, key, status):
    connection.execute(insert(history).values(id=uuid.uuid4().hex, application_id=key,
                                             status=status, created=time.time()))


class JobPool:
    def __init__(self,store):
        self.store=store;metadata.create_all(store.engine)

    def observe(self,jobs,now=None,ttl=86400, *, scope=None):
        now=time.time() if now is None else now
        with self.store.engine.begin() as c:
            if scope is not None:
                c.execute(delete(search_offers).where(search_offers.c.expires_at < now))
            for job in jobs:
                values=dict(payload=job.model_dump(),status='active',last_seen=now,expires_at=now+ttl)
                old=c.execute(select(offers.c.id,offers.c.status,offers.c.payload).where(offers.c.url==job.url)).first()
                if old:
                    if old.status=='expired':values['status']='expired'
                    # Keep the authoritative employer record when a board returns the same URL.
                    if not (scope is not None and old.payload['source'].startswith('official:')):
                        c.execute(update(offers).where(offers.c.id==old.id).values(**values))
                else:c.execute(insert(offers).values(id=digest(job.url),url=job.url,first_seen=now,**values))
                if scope is not None:
                    if self.store.engine.dialect.name == 'sqlite':
                        from sqlalchemy.dialects.sqlite import insert as upsert
                    else:
                        from sqlalchemy.dialects.postgresql import insert as upsert
                    c.execute(upsert(search_offers).values(scope=scope, offer_id=digest(job.url), expires_at=now+ttl)
                              .on_conflict_do_update(index_elements=['scope', 'offer_id'],
                                                     set_={'expires_at': now+ttl}))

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

    def save_workspace(self, payload, user_id="owner", *, connection=None):
        if connection is None:
            with self.store.engine.begin() as transaction:
                return self.save_workspace(payload, user_id, connection=transaction)
        now = time.time()
        values = dict(payload=payload, updated=now, next_collection=now, error=None)
        if self.store.engine.dialect.name == 'sqlite':
            from sqlalchemy.dialects.sqlite import insert as upsert
        else:
            from sqlalchemy.dialects.postgresql import insert as upsert
        connection.execute(upsert(workspace).values(id=user_id, lease_until=0, **values)
                           .on_conflict_do_update(index_elements=['id'], set_={**values, 'lease_until': 0}))

    def settings(self,user_id="owner"):
        with self.store.engine.connect() as c:
            value=c.execute(select(workspace).where(workspace.c.id==user_id)).mappings().first()
            return dict(value) if value else None

    def save_eligibility_answers(self, user_id, answers):
        from .store import Conflict

        saved = self.settings(user_id)
        if not saved:
            raise Conflict('Save your candidate profile before confirming requirements.')
        payload = saved['payload']
        evidence = payload.get('candidate_evidence') or {
            'resume_text': '', 'verified': payload['profile']['verified'],
        }
        facts = {key: value for key, value in evidence.get('confirmed_facts', {}).items()
                 if key.strip().casefold() not in answers}
        payload = {**payload, 'candidate_evidence': {
            **evidence, 'confirmed_facts': {**facts, **answers},
        }}
        now = time.time()
        with self.store.engine.begin() as connection:
            updated = connection.execute(update(workspace).where(
                workspace.c.id == user_id, workspace.c.updated == saved['updated'],
            ).values(payload=payload, updated=now, next_collection=now, lease_until=0))
            if updated.rowcount != 1:
                raise Conflict('Your profile changed. Refresh and submit your answers again.')

    def claim_collection(self,now=None,*,user_id="owner",expected_update=None):
        now=time.time() if now is None else now
        statement = update(workspace).where(workspace.c.id == user_id, workspace.c.next_collection <= now,
                                            workspace.c.lease_until <= now)
        if expected_update is not None:
            statement = statement.where(workspace.c.updated == expected_update)
        with self.store.engine.begin() as c:
            result = c.execute(statement.values(lease_until=now+300))
            return result.rowcount==1

    def finish_collection(self,interval,error=None,*,user_id="owner",expected_update=None):
        statement = update(workspace).where(workspace.c.id == user_id)
        if expected_update is not None:
            statement = statement.where(workspace.c.updated == expected_update)
        with self.store.engine.begin() as c:
            c.execute(statement.values(next_collection=time.time()+interval,lease_until=0,error=error))

    def workspaces(self):
        owner = getattr(self.store, "local_owner", None)
        scope = workspace.c.id == owner if owner is not None else workspace.c.id != 'owner'
        with self.store.engine.connect() as connection:
            return [dict(row) for row in connection.execute(
                select(workspace).where(scope),
            ).mappings()]

    def claim_search(self, key):
        now = time.time()
        with self.store.engine.begin() as connection:
            try:
                with connection.begin_nested():
                    connection.execute(insert(search_checks).values(id=key, next_check=0, lease_until=0))
            except IntegrityError:
                pass
            updated = connection.execute(update(search_checks).where(
                search_checks.c.id == key, search_checks.c.next_check <= now,
                search_checks.c.lease_until <= now,
            ).values(lease_until=now + 600))
        return updated.rowcount == 1

    def finish_search(self, key, interval):
        with self.store.engine.begin() as connection:
            connection.execute(update(search_checks).where(search_checks.c.id == key).values(
                next_check=time.time() + interval, lease_until=0,
            ))

    def workspace_scope(self, user_id):
        from careerpilot.discovery import SearchQuery

        saved = self.settings(user_id) if user_id else None
        if saved and saved['payload'].get('search'):
            return search_scope(user_id, SearchQuery.model_validate(saved['payload']['search']))
        return None

    def public_offers(self, *, scope=None):
        with self.store.engine.connect() as connection:
            rows = connection.execute(select(offers).where(
                visible_offer(scope),
            ).order_by(offers.c.last_seen.desc()).limit(1500)).mappings()
            return [
                {**row, 'status': 'stale' if row['status'] == 'active' and row['expires_at'] < time.time() else row['status']}
                for row in rows if row['payload'].get('synthetic') is False
            ]

    def public_description(self, offer_id, *, scope=None):
        with self.store.engine.connect() as connection:
            payload = connection.execute(select(offers.c.payload).where(
                offers.c.id == offer_id, visible_offer(scope),
            )).scalar_one_or_none()
        if not payload or payload.get('synthetic') is not False:
            raise KeyError('Offer not found')
        return payload.get('description', '')

    def offer(self, url):
        with self.store.engine.connect() as connection:
            return connection.execute(select(offers).where(offers.c.url == url)).mappings().first()

    def has_confirmation(self, user_id, job_id, version):
        with self.store.engine.connect() as connection:
            return connection.execute(select(confirmations.c.id).where(
                confirmations.c.id == digest([user_id, job_id, version]),
            )).scalar_one_or_none() is not None

    def confirm_requirements(self, user_id, run_id, job_id, version, *, enqueue):
        key = digest([user_id, job_id, version])
        if self.store.engine.dialect.name == 'sqlite':
            from sqlalchemy.dialects.sqlite import insert as upsert
        else:
            from sqlalchemy.dialects.postgresql import insert as upsert
        with self.store.engine.begin() as connection:
            connection.execute(upsert(confirmations).values(
                id=key, user_id=user_id, run_id=run_id, job_id=job_id,
                listing_version=version, confirmed_at=time.time(),
            ).on_conflict_do_nothing(index_elements=['id']))
            if not enqueue:
                return 'confirmed'
            connection.execute(upsert(queue).values(
                id=key, run_id=run_id, job_id=job_id, status='queued', created=time.time(), result={},
            ).on_conflict_do_nothing(index_elements=['id']))
            return connection.execute(select(queue.c.status).where(queue.c.id == key)).scalar_one()

    def enqueue(self,run_id,job_id,candidate):
        key=digest([self.store.owner_of(run_id) or candidate.casefold(),job_id])
        try:
            with self.store.engine.begin() as c:
                c.execute(insert(queue).values(id=key,run_id=run_id,job_id=job_id,status='queued',created=time.time(),result={}))
                record_transition(c, key, 'queued')
        except IntegrityError:return False
        return True

    def pending(self):
        with self.store.engine.begin() as c:
            row=c.execute(select(queue).where(queue.c.status.in_(['queued', 'resuming'])).order_by(
                case((queue.c.status == 'resuming', 0), else_=1), queue.c.created,
            ).limit(1)).mappings().first()
            if not row:return None
            changed=c.execute(update(queue).where(queue.c.id==row['id'],queue.c.status==row['status']).values(status='checking'))
            if changed.rowcount == 1:
                record_transition(c, row['id'], 'checking')
            return dict(row) if changed.rowcount==1 else None

    def waiting_session(self, run_id, session_id, *, include_ready=False):
        statuses = ('needs_input', 'ready') if include_ready else ('needs_input',)
        with self.store.engine.connect() as connection:
            rows = connection.execute(select(queue).where(
                queue.c.run_id == run_id, queue.c.status.in_(statuses),
            )).mappings()
            return next((dict(row) for row in rows if row['result'].get('session_id') == session_id), None)

    def waiting_email(self):
        with self.store.engine.connect() as connection:
            rows = connection.execute(select(queue).where(queue.c.status == 'needs_input')).mappings()
            return [dict(row) for row in rows if row['result'].get('awaiting_email_since')]

    def resume_session(self, run_id, session_id):
        with self.store.engine.begin() as connection:
            items = connection.execute(select(queue.c.id, queue.c.result).where(
                queue.c.run_id == run_id, queue.c.status == 'needs_input',
            )).mappings()
            keys = [item['id'] for item in items if item['result'].get('session_id') == session_id]
            if keys:
                connection.execute(update(queue).where(queue.c.id.in_(keys), queue.c.status == 'needs_input')
                                   .values(status='resuming'))
                for key in keys:
                    record_transition(connection, key, 'resuming')

    def save_waiting_answers(self, run_id, session_id, responses):
        with self.store.engine.begin() as connection:
            rows = connection.execute(select(queue).where(
                queue.c.run_id == run_id, queue.c.status == 'needs_input',
            ).with_for_update()).mappings()
            item = next((row for row in rows if row['result'].get('session_id') == session_id), None)
            if not item:
                return False
            result = item['result']
            form = result.get('form', {})
            fields = {field['key']: field for field in form.get('fields', [])}
            findings = form.get('findings', [])
            if any(finding['code'] in {'login_required', 'captcha'} for finding in findings):
                return False
            missing = {finding.get('field') for finding in findings if finding['code'] == 'required_answer_missing'}
            if any(response['schema_hash'] != form.get('schema_hash') or response['url'] != form.get('url')
                   or response['field'] not in missing
                   or fields.get(response['field'], {}).get('label') != response['label']
                   or fields.get(response['field'], {}).get('type') != response['type']
                   for response in responses):
                return False
            keys = {(response['field'], response['schema_hash'], response['url']) for response in responses}
            replies = [reply for reply in result.get('replies', [])
                       if (reply['field'], reply['schema_hash'], reply['url']) not in keys]
            replies.extend(responses)
            updated = connection.execute(update(queue).where(
                queue.c.id == item['id'], queue.c.status == 'needs_input',
            ).values(status='resuming', result={**result, 'replies': replies}))
            if updated.rowcount == 1:
                record_transition(connection, item['id'], 'resuming')
            return updated.rowcount == 1

    def outcome(self,key,status,result):
        from .store import Conflict

        with self.store.engine.begin() as c:
            prior = c.execute(select(queue.c.status).where(queue.c.id == key).with_for_update()).scalar_one()
            if prior in {'submitted', 'uncertain'} and status != prior:
                raise Conflict('A terminal submission requires reconciliation before changing its state.')
            updated = c.execute(update(queue).where(queue.c.id==key, queue.c.status==prior)
                                .values(status=status,result=result))
            if updated.rowcount != 1:
                raise Conflict('Application changed during processing.')
            if prior != status:
                record_transition(c,key,status)

    def record_manual_submission(self, run_id, job_id, outcome):
        owner = self.store.owner_of(run_id)
        if not owner:
            return
        if self.store.engine.dialect.name == 'sqlite':
            from sqlalchemy.dialects.sqlite import insert as upsert
        else:
            from sqlalchemy.dialects.postgresql import insert as upsert
        with self.store.engine.begin() as connection:
            owner_runs = select(run_owners.c.run_id).where(run_owners.c.user_id == owner)
            updated = connection.execute(update(queue).where(
                queue.c.job_id == job_id, queue.c.run_id.in_(owner_runs),
                queue.c.status != 'submitted',
            ).values(status=outcome['status'], result=outcome))
            if not updated.rowcount:
                connection.execute(upsert(queue).values(
                    id=digest([owner, job_id]), run_id=run_id, job_id=job_id,
                    status=outcome['status'], created=time.time(), result=outcome,
                ).on_conflict_do_nothing(index_elements=['id']))

    def record_role_progress(self, user_id, rows):
        """Persist pre-queue lifecycle changes under the role's future queue key.

        The key matches ``enqueue`` (owner + job id), so one role keeps one
        continuous history from discovery through submission.
        """
        if not rows:
            return
        keys = {digest([user_id, row['job_id']]): row for row in rows}
        with self.store.engine.begin() as connection:
            latest = {}
            changes = connection.execute(select(history.c.application_id, history.c.status, history.c.created)
                                         .where(history.c.application_id.in_(keys))
                                         .order_by(history.c.created, history.c.id)).mappings()
            for change in changes:
                latest[change['application_id']] = change['status']
                keys[change['application_id']].setdefault('history', []).append(
                    {'status': change['status'], 'created': change['created']})
            for key, row in keys.items():
                row.setdefault('history', [])
                if latest.get(key) != row['status']:
                    record_transition(connection, key, row['status'])
                    row['history'].append({'status': row['status'], 'created': time.time()})

    def applications(self, user_id=None):
        statement = select(queue).order_by(queue.c.created.desc()).limit(100)
        if user_id is not None:
            statement = statement.join(run_owners, queue.c.run_id == run_owners.c.run_id).where(run_owners.c.user_id == user_id)
        with self.store.engine.connect() as connection:
            rows = [dict(row) for row in connection.execute(statement).mappings()]
            by_id = {row['id']: row for row in rows}
            for row in rows:
                row['history'] = []
            if by_id:
                changes = connection.execute(select(history).where(history.c.application_id.in_(by_id))
                                             .order_by(history.c.created, history.c.id)).mappings()
                for change in changes:
                    by_id[change['application_id']]['history'].append({
                        'status': change['status'], 'created': change['created'],
                    })
            return rows
