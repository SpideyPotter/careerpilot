"""Persistent owner questions for application handoffs; never creates approval."""
from functools import wraps
import time

from sqlalchemy import MetaData, Table, Column, String, Float, JSON, insert, update, select
from sqlalchemy.exc import IntegrityError

from .policy import digest

metadata = MetaData()
notifications = Table('user_notifications', metadata,
    Column('id', String, primary_key=True), Column('run_id', String, nullable=False),
    Column('session_id', String), Column('code', String, nullable=False),
    Column('question', String, nullable=False), Column('context', JSON, nullable=False),
    Column('status', String, nullable=False), Column('created', Float, nullable=False),
    Column('updated', Float, nullable=False))


def ask_user(store, run_id, code, question, *, session_id=None, context=None):
    store.run(run_id)
    metadata.create_all(store.engine)
    context = context or {}
    key = digest([run_id, session_id, code, context.get('field'), question])
    now = time.time()
    values = dict(run_id=run_id, session_id=session_id, code=code, question=question[:2000],
                  context=context, status='open', updated=now)
    with store.engine.begin() as connection:
        if connection.execute(select(notifications.c.id).where(notifications.c.id == key)).first():
            connection.execute(update(notifications).where(notifications.c.id == key).values(**values))
        else:
            try:
                with connection.begin_nested():
                    connection.execute(insert(notifications).values(id=key, created=now, **values))
            except IntegrityError:
                pass
    return key


def list_questions(store, open_only=True, *, user_id=None, run_id=None):
    metadata.create_all(store.engine)
    statement = select(notifications).order_by(notifications.c.created.desc()).limit(100)
    if user_id is not None:
        from .store import run_owners
        statement = statement.join(run_owners, notifications.c.run_id == run_owners.c.run_id).where(run_owners.c.user_id == user_id)
    if run_id is not None:
        statement = statement.where(notifications.c.run_id == run_id)
    if open_only:
        statement = statement.where(notifications.c.status == 'open')
    with store.engine.connect() as connection:
        return [dict(row) for row in connection.execute(statement).mappings()]


def get_question(store, key):
    metadata.create_all(store.engine)
    with store.engine.connect() as connection:
        row = connection.execute(select(notifications).where(notifications.c.id == key)).mappings().first()
        if row is None:
            raise KeyError(key)
        return dict(row)


def resolve_question(store, key, status='resolved'):
    with store.engine.begin() as connection:
        connection.execute(update(notifications).where(notifications.c.id == key).values(
            status=status, updated=time.time()))


def ask_eligibility_questions(store, run_id, job, evidence, url):
    from .fit_requirements import ELIGIBILITY_QUESTIONS, eligibility_checks

    for check in eligibility_checks(job, evidence):
        label, status = check.rsplit(': ', 1)
        if status != 'unverified':
            continue
        question, field_type = ELIGIBILITY_QUESTIONS[label]
        options = [{'label': value, 'value': value} for value in ('Yes', 'No')] if field_type == 'select' else []
        ask_user(store, run_id, 'eligibility_answer_missing', question, context={
            'label': question, 'field': f'{job.id}:{label}', 'requirement': label, 'type': field_type,
            'options': options, 'url': url, 'company': job.company, 'job_id': job.id,
        })


def form_feedback(store, run_id, sid, result):
    fields = {field['key']: field for field in result.get('fields', [])}
    missing = {f.get('field') for f in result.get('findings', []) if f['code'] == 'required_answer_missing'}
    for item in list_questions(store, run_id=run_id):
        if item['run_id'] != run_id or item['session_id'] != sid:
            continue
        field = fields.get(item['context'].get('field'))
        if result.get('status') == 'submitted' or (item['code'] in {'required_answer_missing','upload_failed'}
            and field and (item['code']=='upload_failed' or field['label'] == item['context'].get('label')) and field['key'] not in missing
            and field.get('value') not in ('', False, [], None)):
            resolve_question(store, item['id'])
    if any(item['code'] in {'login_required', 'captcha'} for item in result.get('findings', [])):
        result = {**result, 'findings': [item for item in result['findings'] if item['code'] in {'login_required', 'captcha'}]}
    owner = store.owner_of(run_id)
    for finding in result.get('findings', []):
        code = finding['code']
        field = fields.get(finding.get('field'), {})
        label = str(field.get('label') or finding.get('label') or 'this required field')[:1000]
        context = {'field': field.get('key'), 'label': label, 'type': field.get('type'),
                   'options': field.get('options', []), 'url': result.get('url'), 'schema_hash': result.get('schema_hash')}
        if code == 'required_answer_missing':
            if owner and field and result.get('url') and (result.get('can_advance') or result.get('can_submit')):
                from .form_memory import question_definition, remember_question
                definition = question_definition(field, result['url'])
                if definition:
                    remember_question(store, definition)
                    context['reusable_question_id'] = definition['id']
            question = (f'Please upload your resume for “{label}”. Can you choose a PDF or DOCX in the application panel?'
                        if field.get('type') == 'file' else f'The employer asks: “{label}”. What should I enter?')
        elif code == 'login_required':
            question = finding.get('message') if finding.get('message') and not finding['message'].startswith('Complete employer authentication') else (
                'Workday sign-in is required. Open the employer browser to continue.'
            )
            # Keep the notice key stable for this screen while updating the reason below.
            context['help'] = question
            question = 'Workday sign-in is required.'
        elif code == 'captcha':
            question = 'The employer requires a human verification check. Can you complete it manually, then refresh the form?'
        else:
            question = f'I could not complete “{label}” automatically. Can you review this field on the employer form?'
        if finding.get('message') and code == 'required_answer_missing':
            question = finding['message']
            context['help'] = finding['message']
        ask_user(store, run_id, code, question, session_id=sid, context=context)
    if result.get('status') == 'uncertain':
        ask_user(store, run_id, 'submission_uncertain',
            'I could not confirm submission. Did the employer show a confirmation or send a receipt? Check the employer site before any further attempt; I will not submit again automatically.',
            session_id=sid, context={'type': 'manual', 'url': result.get('url')})
    elif result.get('status') == 'needs_input' and result.get('handoff'):
        ask_user(store, run_id, 'manual_handoff', str(result['handoff']) + '. Can you review the application?',
                 session_id=sid, context={'type': 'manual', 'url': result.get('url')})


def application_feedback(method):
    """Cover both API and Forms MCP calls, including upload exceptions."""
    @wraps(method)
    async def wrapped(self, run_id, *args, **kwargs):
        sid = None if method.__name__ == 'open' else (args[0] if args else kwargs.get('sid'))
        try:
            result = await method(self, run_id, *args, **kwargs)
        except Exception:
            # Preserve the actual exception for the caller; never save raw provider/browser messages.
            if method.__name__ != 'inspect':
                state = self.sessions.get(sid, {})
                context = {'operation': method.__name__, 'url': state.get('job_url'), 'type': 'manual'}
                question = 'I could not complete this application step. Can you open the application and review what is needed?'
                code = 'application_step_failed'
                if method.__name__ == 'upload':
                    code = 'upload_failed'
                    key = args[2] if len(args) > 2 else kwargs.get('field_key')
                    context.update(field=key, type='file')
                    question = 'Your resume upload failed. Can you choose a valid PDF or DOCX and upload it again, or complete the upload on the employer site?'
                elif method.__name__ == 'submit':
                    code = 'submission_blocked'
                    question = 'Submission was blocked before a confirmed receipt. Can you refresh the form and check its required answers and approval?'
                try:
                    ask_user(self.store, run_id, code, question, session_id=sid, context=context)
                except KeyError:
                    pass  # Invalid run IDs must not create owner notifications.
            raise
        if isinstance(result, dict):
            result_sid = result.get('session_id', sid)
            form_feedback(self.store, run_id, result_sid,
                {'url':self.sessions.get(result_sid,{}).get('job_url'),**result})
        return result
    return wrapped
