from fastapi import APIRouter, Request, HTTPException
from pydantic import Field
from typing import Literal

from .contracts import Contract
from .notifications import list_questions, get_question, resolve_question
from .store import Conflict
from .security import require_run_owner

router = APIRouter(prefix='/api/notifications')


class Reply(Contract):
    answer: str = Field(min_length=1, max_length=10000)
    remember: bool = False


@router.get('')
def pending(request: Request):
    from .fit_requirements import ELIGIBILITY_FACTS, valid_github_profile
    from .job_pool import JobPool
    from .pool_service import application_evidence

    store, browser = request.app.state.store, request.app.state.browser
    user_id = request.state.user_id
    pool = JobPool(store)
    applications = pool.applications(user_id)
    sessions = {(row['run_id'], row['result'].get('session_id')): row
                for row in applications if row['status'] in {'needs_input', 'ready', 'resuming'}}
    active = []
    seen_login = set()
    seen_requirements = set()
    facts = None
    for notice in list_questions(store, user_id=user_id):
        sid = notice['session_id']
        row = sessions.get((notice['run_id'], sid))
        live = bool(sid and browser.has_active_session(notice['run_id'], sid))
        if sid and not row and not live:
            if notice['code'] != 'submission_uncertain':
                continue
        parked = bool(row and row['result'].get('parked'))
        if parked and notice['code'] in {'login_required', 'manual_handoff'}:
            continue
        if row and (parked or not live) and notice['code'] == 'required_answer_missing':
            current = row['result'].get('form', {})
            context = notice['context']
            if (current.get('schema_hash') != context.get('schema_hash') or current.get('url') != context.get('url')
                    or any(f['code'] in {'login_required', 'captcha'} for f in current.get('findings', []))
                    or not any(f.get('field') == context.get('field') and f['code'] == 'required_answer_missing'
                               for f in current.get('findings', []))):
                continue
            parked = row['status'] == 'needs_input'
            if not parked:
                continue
        if notice['code'] == 'login_required':
            scope = (notice['run_id'], sid)
            if scope in seen_login:
                continue
            seen_login.add(scope)
        if notice['code'] == 'eligibility_answer_missing':
            context = notice['context']
            offer = pool.offer(context.get('url'))
            if not offer or offer['status'] != 'active':
                continue
            if facts is None:
                saved = pool.settings(user_id)
                evidence = application_evidence(saved['payload'], user_id) if saved else None
                facts = {key.strip().casefold(): value.strip() for key, value in
                         (evidence or {}).get('confirmed_facts', {}).items()}
            requirement = context.get('requirement')
            known = facts.get(ELIGIBILITY_FACTS.get(requirement), '')
            if known.casefold() in {'no', 'false'} or (
                valid_github_profile(known) if context['type'] == 'url' else known.casefold() in {'yes', 'true'}
            ):
                continue
            scope = (context.get('job_id'), requirement)
            if scope in seen_requirements:
                continue
            seen_requirements.add(scope)
        active.append({**notice, 'parked': parked})
    return {'notifications': active}


@router.post('/{key}/acknowledge')
def acknowledge(key: str, request: Request):
    store = request.app.state.store
    require_run_owner(request, get_question(store, key)["run_id"])
    resolve_question(store, key, 'acknowledged')
    return {'status': 'acknowledged'}


class AnswerBatch(Contract):
    answers: dict[str, Reply] = Field(min_length=1, max_length=100)


def question_group(notice):
    context = notice['context']
    return notice['run_id'], notice['session_id'], context.get('schema_hash'), context.get('url')


def reply_value(reply, context):
    value = reply.answer
    if not value.strip():
        raise HTTPException(422, 'Enter an answer for every displayed question')
    if context.get('type') in {'checkbox', 'radio'}:
        if value.casefold() not in {'yes', 'no', 'true', 'false'}:
            raise HTTPException(422, 'Answer Yes or No')
        return value.casefold() in {'yes', 'true'}
    if context.get('type') == 'select' and value not in {item['value'] for item in context.get('options', [])}:
        raise HTTPException(422, 'Choose an answer from the employer’s options')
    return value


def answer_eligibility(request, pool, first, body):
    from .fit_requirements import ELIGIBILITY_FACTS, valid_github_profile

    group = [notice for notice in pending(request)['notifications']
             if notice['code'] == first['code'] and question_group(notice) == question_group(first)]
    ids = {notice['id'] for notice in group}
    if first['id'] not in ids or ids != set(body.answers):
        raise Conflict('The questions changed. Refresh and answer the current set.')
    values = {}
    for notice in group:
        context = notice['context']
        value = reply_value(body.answers[notice['id']], context).strip()
        if context['type'] == 'url' and not valid_github_profile(value):
            raise HTTPException(422, 'Enter the URL of your public GitHub profile.')
        values[ELIGIBILITY_FACTS[context['requirement']]] = value
    owner = request.state.user_id
    pool.save_eligibility_answers(owner, values)
    for notice in list_questions(pool.store, user_id=owner):
        if (notice['code'] == 'eligibility_answer_missing'
                and ELIGIBILITY_FACTS.get(notice['context'].get('requirement')) in values):
            resolve_question(pool.store, notice['id'])
    return {'status': 'reassessment_scheduled', 'count': len(group)}


@router.post('/{key}/answers')
async def answer_batch(key: str, body: AnswerBatch, request: Request):
    from .form_memory import save_answers
    from .job_pool import JobPool

    store, browser = request.app.state.store, request.app.state.browser
    first = get_question(store, key)
    require_run_owner(request, first['run_id'])
    run_id, sid, schema, url = question_group(first)
    pool = JobPool(store)
    if first['code'] == 'eligibility_answer_missing':
        return answer_eligibility(request, pool, first, body)
    async with browser.lock:
        group = [notice for notice in pending(request)['notifications']
                 if question_group(notice) == (run_id, sid, schema, url)
                 and notice['code'] == 'required_answer_missing'
                 and notice['context'].get('type') not in {'file', 'password'}]
        if key not in {notice['id'] for notice in group} or set(body.answers) != {notice['id'] for notice in group}:
            raise Conflict('The questions changed. Refresh and answer the current set.')
        responses = []
        remembered = {}
        for notice in group:
            context = notice['context']
            reply = body.answers[notice['id']]
            value = reply_value(reply, context)
            responses.append({**{k: context[k] for k in ('field', 'label', 'type', 'schema_hash', 'url')},
                              'value': value})
            if reply.remember and context.get('reusable_question_id'):
                label = next((option['label'] for option in context.get('options', [])
                              if option['value'] == value), str(value))
                if len(label) <= 500:
                    remembered[context['reusable_question_id']] = label

        form = None
        if first['session_id'] is None:
            raise Conflict('This notice has no employer session')
        if group[0]['parked']:
            if not pool.save_waiting_answers(run_id, sid, responses):
                raise Conflict('The application is already moving. Refresh the current questions.')
        else:
            current = await browser.inspect(run_id, sid)
            if current['schema_hash'] != schema or current['url'] != url:
                raise Conflict('The form changed. Open the application to review its current questions.')
            fields = {field['key']: field for field in current['fields']}
            if any(fields.get(reply['field'], {}).get('label') != reply['label']
                   or fields.get(reply['field'], {}).get('type') != reply['type'] for reply in responses):
                raise Conflict('The employer fields changed. Refresh the current questions.')
            try:
                form = await browser.fill(run_id, sid, schema, {reply['field']: reply['value'] for reply in responses})
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            actual = {field['key']: field for field in form['fields']}
            if any(actual.get(reply['field'], {}).get('value') != reply['value']
                   or actual.get(reply['field'], {}).get('label') != reply['label'] for reply in responses):
                raise Conflict('Some answers could not be verified. Refresh the form to see what remains.')
            pool.resume_session(run_id, sid)
        for notice in group:
            resolve_question(store, notice['id'])
        if remembered:
            save_answers(store, request.state.user_id, remembered)
    return {'status': 'prioritized', 'count': len(group), 'form': form, 'run_id': run_id, 'session_id': sid}


@router.post('/{key}/answer')
async def answer(key: str, body: Reply, request: Request):
    return await answer_batch(key, AnswerBatch(answers={key: body}), request)


class LoginAction(Contract):
    action: Literal['frame', 'click', 'text', 'paste', 'key', 'scroll', 'resume', 'use_saved', 'create_account'] = 'frame'
    x: float = Field(default=0, ge=0, le=2000, allow_inf_nan=False)
    y: float = Field(default=0, ge=0, le=1500, allow_inf_nan=False)
    text: str = Field(default='', max_length=512)
    key: Literal['Tab', 'Shift+Tab', 'Backspace', 'Delete', 'Enter', 'ArrowUp',
                 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Escape', 'Home', 'End'] | None = None
    delta: float = Field(default=0, ge=-1000, le=1000, allow_inf_nan=False)


@router.post('/{key}/login-handoff')
async def login_handoff(key: str, body: LoginAction, request: Request):
    import base64
    from careerpilot.application_workflow import get_application_job, official_destination
    from careerpilot.browser.executor import origin_for
    from careerpilot.job_pool import JobPool
    from careerpilot.employer_credentials import has_credentials, workday_origin
    from careerpilot.browser.workday_accounts import ACCOUNT_STATUS, sign_in

    store, browser = request.app.state.store, request.app.state.browser
    question = get_question(store, key)
    run_id = question['run_id']
    require_run_owner(request, run_id)
    if question['code'] != 'login_required' or question['status'] != 'open':
        raise Conflict('This notification does not have an active sign-in handoff')
    pool = JobPool(store)
    async with browser.lock:
        sid = question['session_id']
        if not sid:
            raise Conflict('This notification has no browser session')
        if not browser.has_active_session(run_id, sid):
            item = pool.waiting_session(run_id, sid)
            if not item or item['result'].get('parked'):
                raise Conflict('This sign-in notice is out of date. Refresh your application questions.')
            job = get_application_job(store, run_id, job_id=item['job_id'])
            opened = await browser.open(run_id, official_destination(store, run_id, job))
            sid = opened['session_id']
            form = await browser.start_application(run_id, sid)
            pool.outcome(item['id'], 'needs_input', {**item['result'], 'session_id': sid, 'form': form})
            # The resumed page may have created a replacement sign-in notice.
            replacement = next((item for item in list_questions(store, run_id=run_id)
                                if item['session_id'] == sid and item['code'] == 'login_required'), None)
            if replacement:
                resolve_question(store, key, 'replaced')
                key = replacement['id']
            else:
                from .notifications import ask_user
                new_key = ask_user(store, run_id, 'login_required', question['question'], session_id=sid,
                                   context=question['context'])
                resolve_question(store, key, 'replaced')
                key = new_key
        state = browser.state(run_id, sid)
        page = state['page']
        if origin_for(page.url) != state['origin']:
            raise Conflict('The employer sign-in page left the allowed origin')
        form = await browser.inspect(run_id, sid)
        on_login = any(finding['code'] in {'login_required', 'captcha'} for finding in form['findings'])
        workday = not state['ashby'] and state['origin'].endswith('.myworkdayjobs.com')
        has_saved = workday and has_credentials(store, request.state.user_id, workday_origin(state['origin']))
        if body.action in {'use_saved', 'create_account'}:
            if not workday or not on_login or any(f['code'] == 'captcha' for f in form['findings']):
                raise Conflict('Use the employer page to complete any verification first')
            outcome = await sign_in(store, request.state.user_id, state, create=body.action == 'create_account')
            state['login_message'] = ACCOUNT_STATUS.get(outcome)
            form = await browser.inspect(run_id, sid)
            on_login = any(finding['code'] in {'login_required', 'captcha'} for finding in form['findings'])
            has_saved = has_credentials(store, request.state.user_id, state['origin'])
        form_ready = form.get('application_open') or form['can_advance'] or form['can_submit']
        # Some Workday tenants return to the posting after sign-in. Re-enter only
        # through the named application controls and only on the authorized origin.
        if workday and not on_login and not form_ready and body.action in {'frame', 'resume', 'use_saved'}:
            controls = page.locator('[data-automation-id="adventureButton"]:visible, '
                                    '[data-automation-id="jobPostingApplyButton"]:visible').or_(
                page.get_by_role('button', name='Apply Manually', exact=True))
            location = page.url
            if await controls.count() == 1 and state.get('last_reentered') != location:
                state['last_reentered'] = location
                form = await browser.start_application(run_id, sid)
                on_login = any(finding['code'] in {'login_required', 'captcha'} for finding in form['findings'])
                form_ready = form.get('application_open') or form['can_advance'] or form['can_submit']
        if form_ready and not on_login and not state.get('handoff_session_saved'):
            await browser.save_session(run_id, sid)
            state['handoff_session_saved'] = True
        if body.action == 'resume' or (body.action in {'use_saved', 'create_account'} and form_ready and not on_login):
            if on_login or not form_ready:
                raise Conflict('Finish employer sign-in first, then resume when the application form appears')
            pool.resume_session(run_id, sid)
            resolve_question(store, key)
            return {'status': 'resuming', 'notification_id': key}
        if on_login:
            state['snapshot'] = None
            if body.action == 'click':
                viewport = page.viewport_size
                if viewport and body.x < viewport['width'] and body.y < viewport['height']:
                    await page.mouse.click(body.x, body.y)
            elif body.action == 'text' and body.text:
                await page.keyboard.insert_text(body.text)
            elif body.action == 'paste' and body.text:
                target = page.locator('input:focus, textarea:focus')
                if await target.count() != 1 or not await target.is_editable():
                    raise Conflict('Click a Workday input before pasting')
                try:
                    await target.fill(body.text, timeout=2500)
                except Exception:
                    raise Conflict('Paste was not applied. Click the Workday input and try again.') from None
            elif body.action == 'key' and body.key:
                await page.keyboard.press(body.key)
            elif body.action == 'scroll':
                await page.mouse.wheel(0, body.delta)
        if not on_login and form_ready:
            return {'status': 'ready_to_resume', 'notification_id': key}
        if body.action in {'text', 'paste'}:
            if not on_login:
                raise Conflict('Wait for the Workday sign-in fields before entering text')
            return {'status': 'pasted' if body.action == 'paste' else 'typed', 'notification_id': key}
        # Keep the screenshot in memory and conceal password inputs, including revealed ones.
        shot = await page.screenshot(type='jpeg', quality=65, timeout=5000,
                                     mask=[page.locator('input[type=password], input[name*="password" i], input[data-automation-id*="password" i], input[autocomplete$="password"]')])
        return {'status': 'sign_in' if on_login else 'loading', 'notification_id': key,
                'frame': base64.b64encode(shot).decode('ascii'),
                'login_message': state.get('login_message') if on_login else 'Workday has not shown the application form yet.',
                'can_use_saved': bool(workday and has_saved and on_login),
                'can_create_account': bool(workday and not has_saved and on_login)}
