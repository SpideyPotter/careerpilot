"""Owner-scoped lifecycle projection for every current employer listing."""
from careerpilot.contracts import Job, Match, Profile
from careerpilot.application_workflow import has_automatic_fit
from careerpilot.browser.executor import BrowserExecutor
from careerpilot.fit_requirements import eligibility_checks
from careerpilot.pool_service import application_evidence


def role_progress(pool, owner, offers, applications):
    store = pool.store
    existing = {row['job_id'] for row in applications}
    latest = {}
    for run in store.list_runs(owner):
        saved = store.get_kind(run['id'], 'jobs')
        if saved:
            for job in saved[0]['jobs']:
                latest.setdefault(job['id'], run)
    settings = pool.settings(owner)
    evidence = application_evidence(settings['payload'], owner) if settings else None
    browser = BrowserExecutor(store)
    details = {}
    rows = []
    for offer in offers:
        job = Job.model_validate(offer['payload'])
        if job.id in existing:
            continue
        run = latest.get(job.id)
        status, message = 'discovered', 'Waiting for assessment.'
        score = None
        if offer['status'] != 'active':
            status, message = 'listing_unavailable', 'The employer listing is unavailable.'
        elif run:
            if run['id'] not in details:
                saved = store.get_kind(run['id'], 'fit-details')
                details[run['id']] = {item['match']['job_id']: item for item in saved[0]['matches']} if saved else {}
            detail = details[run['id']].get(job.id)
            if run['status'] in {'queued', 'running'}:
                status, message = 'reassessing', 'Ranking this role against your profile.'
            elif run['status'] == 'retry_scheduled':
                status, message = 'retry_scheduled', 'Ranking will retry automatically. Your saved answers are retained.'
            elif run['status'] in {'failed', 'interrupted'}:
                status, message = 'assessment_failed', 'Ranking stopped before this role could proceed.'
            elif detail:
                match = Match.model_validate(detail['match'])
                score = match.score
                profile = Profile.model_validate(run['request']['profile'])
                if not has_automatic_fit(profile, job, match, detail['score_components']['role'] * 4):
                    status, message = 'low_fit', 'Below your automatic application criteria.'
                elif eligibility_checks(job, evidence):
                    status, message = 'eligibility_input', '; '.join(eligibility_checks(job, evidence))
                elif not browser.supports(job.url):
                    from careerpilot.browser.executor import BLOCKED_ATS, ats_for
                    status = 'unsupported_form'
                    message = BLOCKED_ATS.get(ats_for(job.url), 'Automatic filling is not available for this employer form yet.')
                else:
                    status, message = 'not_queued', 'Fit assessment complete. Awaiting application scheduling.'
        rows.append({'id': offer['id'], 'job_id': job.id, 'run_id': run['id'] if run else None,
                     'status': status, 'result': {'progress_message': message}, 'score': score})
    pool.record_role_progress(owner, rows)
    return rows
