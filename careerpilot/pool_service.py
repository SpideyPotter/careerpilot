"""Backend collection, matching and application preparation from the offer pool."""
import asyncio
import logging
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from pydantic import Field,model_validator
from careerpilot.contracts import Contract,Profile,Job,JobBatch,MatchBatch
from careerpilot.discovery import SearchQuery, SearchResult
from careerpilot.application_workflow import CandidateEvidence,official_destination,prepare_actual_application,require_application_eligibility
from careerpilot.job_pool import JobPool, search_scope
from careerpilot.mcp_client import call_tool
from careerpilot.store import Conflict


class WorkspaceSettings(Contract):
    profile:Profile
    candidate_evidence:CandidateEvidence|None=None
    search:SearchQuery
    collection_enabled:bool=True
    interval_seconds:int=Field(default=1800,ge=300,le=86400)
    prepare_applications:bool=True
    auto_submit: bool = False
    resume_document: str | None = Field(default=None, max_length=2_800_000)
    learned_answers: dict[str, str] = Field(default_factory=dict, max_length=100)

    @model_validator(mode='after')
    def verified_evidence(self):
        if self.candidate_evidence is not None and not self.candidate_evidence.verified:
            raise ValueError('Verify resume and project information before saving')
        return self


def application_evidence(payload, user_id):
    evidence = payload.get('candidate_evidence')
    checksum = payload.get('resume_document')
    if not evidence or not evidence.get('verified') or not re.fullmatch(r'[a-f0-9]{64}', checksum or ''):
        return evidence
    facts = evidence.get('confirmed_facts', {})
    if any(key.strip().casefold() == 'public github profile' for key in facts):
        return evidence
    from careerpilot.resume_parser import github_profile_from_pdf

    github = github_profile_from_pdf(Path('data/documents') / user_id / checksum / 'Resume.pdf')
    return {**evidence, 'confirmed_facts': {**facts, 'public github profile': github}} if github else evidence


async def refresh_official_pool(pool):
    from careerpilot.official_careers import collect_official_jobs

    key = 'official-careers-v1'
    if not pool.claim_search(key):
        return
    try:
        jobs, errors = await collect_official_jobs()
        pool.observe(jobs)
        if not jobs and errors:
            raise RuntimeError('Employer careers pages could not be fetched')
    except Exception:
        pool.finish_search(key, 300)
        raise
    pool.finish_search(key, 1800)


async def collect_once(store, user_id):
    pool = JobPool(store)
    saved = pool.settings(user_id)
    if not saved:
        return
    settings = WorkspaceSettings.model_validate(saved['payload'])
    if not settings.collection_enabled or not pool.claim_collection(
        user_id=user_id, expected_update=saved['updated']
    ):
        return
    error = None
    try:
        result = SearchResult.model_validate(
            await call_tool('jobs', 'search_jobspy', {'search': settings.search.model_dump()})
        )
        pool.observe([job for job in result.jobs if not job.synthetic],
                     scope=search_scope(user_id, settings.search))
        if result.source_errors:
            error = 'Search sources unavailable: ' + ', '.join(sorted(result.source_errors))
    except Exception:
        logging.exception('Selected job sources could not be refreshed')
        error = 'Selected job sources could not be refreshed.'
    try:
        current = pool.settings(user_id)
        if not current or current['updated'] != saved['updated']:
            return
        try:
            create_pool_assessment(store, user_id, settings)
        except Conflict:
            pass
    except Exception:
        logging.exception('Job assessment could not be scheduled')
        error = 'Job assessment could not be scheduled.'
    finally:
        pool.finish_collection(settings.interval_seconds, error, user_id=user_id,
                               expected_update=saved['updated'])


def create_pool_assessment(store, user_id, settings):
    from sqlalchemy import select
    from careerpilot.store import runs, run_owners
    with store.engine.connect() as connection:
        outstanding = connection.execute(select(runs.c.id).join(run_owners, runs.c.id == run_owners.c.run_id)
            .where(run_owners.c.user_id == user_id, runs.c.status.in_(['queued', 'running', 'retry_scheduled']))
            .limit(1)).first()
        if outstanding:
            raise Conflict('An assessment is already in progress')
    active = [Job.model_validate(row['payload']) for row in JobPool(store).public_offers(
        scope=search_scope(user_id, settings.search))
              if row['status'] == 'active']
    if not active:
        raise Conflict('There are no active shared listings to assess')
    request = {
        'profile': settings.profile.model_dump(), 'source': 'pool', 'architecture': 'sequential',
        'candidate_evidence': application_evidence(settings.model_dump(), user_id),
    }
    # Each batch can finish and release its applications independently.
    # Put recently answered roles first.
    from careerpilot.notifications import list_questions
    answered = {notice['context'].get('job_id') for notice in
                list_questions(store, user_id=user_id, open_only=False)
                if notice['code'] == 'eligibility_answer_missing' and notice['status'] == 'resolved'}
    active.sort(key=lambda job: job.id not in answered)
    first_run = None
    for offset in range(0, len(active), 5):
        run_id = store.create_run(request, user_id=user_id, initial_artifacts=[
            ('jobs', JobBatch(jobs=active[offset:offset + 5]).model_dump(), 'backend.pool'),
        ])
        first_run = first_run or run_id
    return first_run


def workday_status_endpoint(url):
    """Read-only CXS detail endpoint for a supported Workday job URL, or None."""
    parsed=urlsplit(url)
    if parsed.scheme!='https' or not parsed.hostname or not parsed.hostname.endswith('.myworkdayjobs.com') or parsed.username:
        return None
    parts=parsed.path.strip('/').split('/')
    if 'job' not in parts or len(parts)<4:return None
    index=parts.index('job')
    site=parts[index-1]
    tenant=parsed.hostname.split('.')[0]
    if not re.fullmatch(r'[\w-]+',site):return None
    return f'https://{parsed.netloc}/wday/cxs/{tenant}/{site}/'+ '/'.join(parts[index:])


def workday_activity(status_code, info):
    if status_code in {404,410}:return 'expired'
    if status_code!=200:return 'unknown'
    if info.get('canApply') is True and info.get('posted') is True:return 'active'
    if info.get('canApply') is False:return 'expired'
    return 'unknown'


async def verify_workday_active(url):
    endpoint=workday_status_endpoint(url)
    if not endpoint:return 'unknown'
    try:
        async with httpx.AsyncClient(timeout=15,follow_redirects=False) as client:
            response=await client.get(endpoint)
        if response.status_code in {404,410}:return 'expired'
        response.raise_for_status();info=response.json().get('jobPostingInfo',{})
        if info.get('canApply') is True and info.get('posted') is True:return 'active'
        if info.get('canApply') is False:return 'expired'
    except Exception:return 'unknown'
    return 'unknown'


async def verify_posting_active(url):
    from careerpilot.browser.executor import ashby_posting
    from careerpilot.official_careers import collect_ashby

    from careerpilot.browser.executor import greenhouse_posting, lever_posting

    hosted = greenhouse_posting(url) or lever_posting(url)
    if hosted:
        board, key = hosted[1], hosted[2]
        api = (f'https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{key}' if greenhouse_posting(url)
               else f'https://api.lever.co/v0/postings/{board}/{key}')
        try:
            async with httpx.AsyncClient(timeout=12, follow_redirects=False, trust_env=False) as client:
                response = await client.get(api)
        except httpx.HTTPError:
            return 'unknown'
        return {200: 'active', 404: 'expired'}.get(response.status_code, 'unknown')
    posting = ashby_posting(url)
    if not posting:
        return await verify_workday_active(url)
    try:
        async with httpx.AsyncClient(timeout=12, follow_redirects=False, trust_env=False) as client:
            jobs = await collect_ashby(client, posting[1], '', posting[1])
    except (httpx.HTTPError, ValueError, KeyError):
        return 'unknown'
    return 'active' if any(job.url.rstrip('/') == url.rstrip('/') for job in jobs) else 'expired'


def ask_for_phone_country(store, run_id, sid, form):
    from careerpilot.notifications import form_feedback

    country = next((field for field in form['fields'] if field['label'].rstrip('*').strip() == 'Country'), None)
    if not country:
        return form
    findings = [finding for finding in form['findings']
                if (finding.get('label') or '').rstrip('*').strip() != 'Country Phone Code']
    findings.append({'code': 'required_answer_missing', 'field': country['key'], 'label': country['label'],
                     'message': 'Workday did not offer your saved dialing code. Confirm the Country field first.'})
    form = {**form, 'status': 'needs_input', 'findings': findings}
    form_feedback(store, run_id, sid, form)
    return form


EMAIL_WAIT_SECONDS = 1800
_email_checked = {}


async def employer_sign_in(store, browser, owner, run_id, sid, form, settings, prior, *, gmail=None, wait=45):
    """Sign in, or create an account, and complete email verification from Gmail.

    Returns ``(form, awaiting_email_since)``; the second value is set when the
    verification email has not arrived yet, so the item can wait without
    blocking the worker.
    """
    from careerpilot.employer_credentials import has_credentials, release_attempt
    from careerpilot.browser.email_verification import apply_verification, email_connected, wait_for_verification
    from careerpilot.browser.workday_accounts import ACCOUNT_STATUS, sign_in
    from careerpilot.notifications import form_feedback

    state = browser.state(run_id, sid)
    origin = state['origin']
    mailbox = email_connected(store, owner)
    since = prior.get('awaiting_email_since')
    status = None
    try:
        if since and mailbox:
            status = 'verification'
        elif has_credentials(store, owner, origin):
            since = time.time()
            status = await sign_in(store, owner, state)
        elif settings.get('auto_submit') and mailbox:
            # Account creation is part of the user's automatic-application consent
            # and needs a connected mailbox to finish the employer's verification.
            since = time.time()
            status = await sign_in(store, owner, state, create=True)
            store.log(run_id, 'browser', 'employer_account', 'created', detail={'origin': origin})
        if status in {'verification', 'unconfirmed'} and mailbox:
            found = await wait_for_verification(store, owner, origin, since, timeout=wait, gmail=gmail)
            if not found:
                if status == 'verification' and time.time() - since < EMAIL_WAIT_SECONDS:
                    return await browser.inspect(run_id, sid), since
                state['login_message'] = ('The employer’s verification email did not arrive. '
                                          'Check your inbox, then continue sign-in here.')
            else:
                applied = await apply_verification(state, found)
                store.log(run_id, 'browser', 'email_verification', applied, detail={'origin': origin, 'kind': found[0]})
                if applied == 'verified':
                    release_attempt(store, owner, origin)
                    await state['page'].goto(state['job_url_original'], wait_until='domcontentloaded', timeout=30000)
                    reopened = await browser.start_application(run_id, sid)
                    if any(f['code'] == 'login_required' for f in reopened['findings']):
                        status = await sign_in(store, owner, state)
                else:
                    status = None
        if status:
            state['login_message'] = ACCOUNT_STATUS.get(status, state.get('login_message'))
    except Conflict as exc:
        state['login_message'] = str(exc)
    form = await browser.inspect_and_autofill(run_id, sid)
    if state.get('authenticated'):
        await browser.save_session(run_id, sid)
    elif state.get('login_message'):
        form = {**form, 'findings': [
            {**finding, 'message': state['login_message']} if finding['code'] == 'login_required' else finding
            for finding in form['findings']
        ]}
        form_feedback(store, run_id, sid, form)
    return form, None


async def resume_email_waits(store, pool, *, gmail=None):
    """Re-queue applications whose employer verification email has now arrived."""
    from careerpilot.browser.email_verification import find_verification
    from careerpilot.browser.executor import origin_for
    from careerpilot.application_workflow import get_application_job, official_destination

    for item in pool.waiting_email():
        if time.time() - _email_checked.get(item['id'], 0) < 60:
            continue
        _email_checked[item['id']] = time.time()
        since = item['result']['awaiting_email_since']
        owner = store.owner_of(item['run_id'])
        try:
            job = get_application_job(store, item['run_id'], job_id=item['job_id'])
            origin = origin_for(official_destination(store, item['run_id'], job))
            expired = time.time() - since >= EMAIL_WAIT_SECONDS
            if expired or await find_verification(store, owner, origin, since, gmail=gmail):
                pool.resume_session(item['run_id'], item['result'].get('session_id'))
        except Exception:
            logging.exception('Email verification check failed')


async def prepare_next(store,browser,verify=verify_posting_active):
    pool=JobPool(store);item=pool.pending()
    if not item:return
    owner = store.owner_of(item['run_id'])
    if owner is None:
        pool.outcome(item['id'], 'needs_input', {'reason': 'Legacy application has no account'})
        return True
    try:
        jobs=JobBatch.model_validate(store.get_kind(item['run_id'],'jobs')[0])
        job=next(j for j in jobs.jobs if j.id==item['job_id'])
        require_application_eligibility(store, item['run_id'], job)
        destination = official_destination(store, item['run_id'], job)
        status=await verify(destination)
        if status=='unknown' and hasattr(browser,'workday_activity'):
            # Workday rate-limits Python's HTTP client; ask the applying browser instead.
            status=await browser.workday_activity(destination)
        pool.mark(job.url,status)
        if status!='active':
            pool.outcome(item['id'],'expired' if status=='expired' else 'needs_input',{'reason':'Job activity could not be confirmed','activity':status})
            if status!='expired':
                from .notifications import ask_user
                ask_user(store,item['run_id'],'job_activity_unknown',
                    f'I could not verify that “{job.title}” is still accepting applications. Can you check the original job page?',
                    context={'url':job.url,'job_id':job.id,'type':'manual'})
            return True
        settings = pool.settings(owner)
        if not settings or not settings['payload'].get('prepare_applications') or not settings['payload'].get('collection_enabled'):
            pool.outcome(item['id'], 'needs_input', {'reason': 'Automatic preparation is paused'})
            return True
        run_id = item['run_id']
        async with browser.lock:
            sid = item['result'].get('session_id')
            if sid and browser.has_active_session(run_id, sid):
                browser.state(run_id, sid)['parked'] = False
                result = {'session_id': sid, 'form': await browser.inspect_and_autofill(run_id, sid)}
            else:
                result = await prepare_actual_application(store, browser, run_id, job.id)
                sid = result['session_id']
            form = result['form']
            if (any(finding['code'] == 'login_required' for finding in form['findings'])
                    and not any(finding['code'] == 'captcha' for finding in form['findings'])
                    and destination.startswith('https://') and '.myworkdayjobs.com/' in destination):
                form, awaiting = await employer_sign_in(store, browser, owner, run_id, sid, form,
                                                        settings['payload'], item['result'])
                if awaiting:
                    pool.outcome(item['id'], 'needs_input', {
                        **item['result'], 'session_id': sid, 'form': form, 'parked': True,
                        'awaiting_email_since': awaiting, 'progress_message':
                            'Waiting for the employer’s verification email. CareerPilot will continue automatically.',
                    })
                    browser.state(run_id, sid)['parked'] = True
                    return True
            from careerpilot.browser.executor import PhoneCountryMismatch
            replies = sorted(item['result'].get('replies', []),
                             key=lambda reply: reply['label'].rstrip('*').strip() != 'Country')
            for _ in range(12):
                for reply in list(replies):
                    if (reply['url'] == form['url'] and reply['schema_hash'] == form['schema_hash']
                            and any(field['key'] == reply['field'] and field['label'] == reply['label']
                                    and field['type'] == reply['type'] and field['value'] != reply['value']
                                    for field in form['fields'])):
                        try:
                            form = await browser.fill(run_id, sid, form['schema_hash'], {reply['field']: reply['value']})
                        except PhoneCountryMismatch:
                            form = ask_for_phone_country(store, run_id, sid, await browser.inspect(run_id, sid))
                            break
                        except (ValueError, Conflict):
                            replies.remove(reply)
                            form = await browser.inspect(run_id, sid)
                            break
                resume = settings['payload'].get('resume_document')
                missing = {finding.get('field') for finding in form['findings']
                           if finding['code'] == 'required_answer_missing'}
                resume_fields = [field for field in form['fields']
                                 if field['key'] in missing and field['type'] == 'file'
                                 and re.search(r'\b(resume|résumé|cv)\b', field['label'], re.I)]
                if isinstance(resume, str) and re.fullmatch(r'[0-9a-f]{64}', resume) and len(resume_fields) == 1:
                    from careerpilot.browser.documents import register_document

                    ref = register_document(store, run_id, f'{owner}/{resume}/Resume.pdf')
                    form = await browser.upload(run_id, sid, form['schema_hash'], resume_fields[0]['key'], ref.model_dump())
                if form['findings'] or form.get('handoff'):
                    break
                if form['can_submit']:
                    if (os.getenv('CP_ENABLE_BROWSER_SUBMIT') == '1'
                            and settings['payload'].get('auto_submit') and settings['payload'].get('collection_enabled')
                            and not store.run(run_id)['request'].get('ranking_only')):
                        from careerpilot.contracts import ArtifactRef
                        from careerpilot.browser.ledger import approve_snapshot
                        from careerpilot.application_workflow import application_eligibility, automatically_selected
                        match, _, _ = application_eligibility(store, run_id, job)
                        profile = Profile.model_validate(settings['payload']['profile'])
                        latest = pool.settings(owner)
                        if (profile.model_dump() == store.get_kind(run_id, 'profile')[0]
                                and latest and latest['payload'] == settings['payload']
                                and automatically_selected(store, run_id, job, match, profile)):
                            prepared = await browser.prepare(run_id, sid)
                            if prepared.get('snapshot_ref'):
                                ref = ArtifactRef.model_validate(prepared['snapshot_ref'])
                                approval = approve_snapshot(store, run_id, ref, automatic=True)
                                outcome = await browser.submit(run_id, sid, approval['approval_id'], automatic=True)
                                if outcome['status'] == 'not_submitted':
                                    # Nothing was sent; keep it waiting with the employer's message instead of retrying blindly.
                                    pool.outcome(item['id'], 'needs_input', {**outcome, 'reason': 'The employer form rejected the submission: '
                                                                             + '; '.join(outcome['errors'])})
                                else:
                                    pool.outcome(item['id'], outcome['status'], outcome)
                                await browser.close(run_id, sid)
                                return True
                    break
                if not form['can_advance']:
                    break
                following = await browser.advance(run_id, sid)
                if following == form:
                    break
                form = following
            outcome_status = 'ready' if form['can_submit'] and not form['findings'] else 'needs_input'
            # Retain the question and replies in the queue when releasing a waiting tab.
            parked = bool(form['findings']) and all(
                finding['code'] == 'required_answer_missing'
                and any(field['key'] == finding.get('field')
                        and field['type'] not in {'file', 'password'} for field in form['fields'])
                for finding in form['findings']
            )
            pool.outcome(item['id'], outcome_status, {
                'session_id': sid, 'form': form, 'parked': parked, 'replies': replies,
            })
            if parked:
                browser.state(run_id, sid)['parked'] = True
                try:
                    await browser.save_session(run_id, sid)
                except OSError:
                    logging.warning('Could not persist waiting browser session')
    except Exception as exc:
        logging.exception('Application preparation failed for %s', item['job_id'])
        pool.outcome(item['id'],'needs_input',{'error_type':type(exc).__name__})
        from .notifications import ask_user
        ask_user(store,item['run_id'],'preparation_failed',
            'I could not prepare this application. Can you review the employer form?',
            context={'job_id':item['job_id'],'type':'manual'})
    return True


async def preparation_loop(store, browser):
    while True:
        if not await prepare_next(store, browser):
            await asyncio.sleep(1)


def record_lifecycles(store, pool):
    """Persist each account's pre-queue role states even when nobody is viewing them."""
    from careerpilot.lifecycle import role_progress

    for saved in pool.workspaces():
        try:
            offers = pool.public_offers(scope=pool.workspace_scope(saved['id']))
            role_progress(pool, saved['id'], offers, pool.applications(saved['id']))
        except Exception:
            logging.exception('Lifecycle recording failed')


async def background_loop(store, browser):
    worker = asyncio.create_task(preparation_loop(store, browser))
    last_projection = 0
    try:
        while True:
            pool = JobPool(store)
            try:
                await refresh_official_pool(pool)
            except Exception:
                logging.exception('Official careers refresh failed')
            for saved in pool.workspaces():
                if saved['next_collection'] <= time.time():
                    await collect_once(store, saved['id'])
            try:
                await resume_email_waits(store, pool)
            except Exception:
                logging.exception('Email verification polling failed')
            if time.time() - last_projection >= 120:
                last_projection = time.time()
                record_lifecycles(store, pool)
            await asyncio.sleep(15)
    finally:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
