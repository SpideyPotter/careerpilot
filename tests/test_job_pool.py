import asyncio
from types import SimpleNamespace

import pytest

from careerpilot.store import Store
from careerpilot.job_pool import JobPool
from careerpilot.contracts import Job, JobBatch, Match, MatchBatch
from careerpilot.pool_service import collect_once, prepare_next, refresh_official_pool


def job():
    return Job(id='j',title='Intern',company='Test',location='Hyderabad',skills=[],description='Internship',source='official:test',url='https://employer.myworkdayjobs.com/site/job/city/id',synthetic=False)


def test_pool_survives_restart_deduplicates_and_tracks_freshness(tmp_path):
    url='sqlite:///'+str(tmp_path/'pool.db');s=Store(url);p=JobPool(s)
    p.observe([job(),job()],now=100,ttl=10)
    assert len(p.list(now=105))==1
    p.observe([],now=106)
    assert p.list(now=106)[0]['status']=='active'
    assert p.list(now=111)[0]['status']=='stale'
    p.mark(job().url,'expired',now=112);p.observe([job()],now=113)
    assert p.list(now=114)[0]['status']=='expired'
    s.engine.dispose();s=Store(url)
    assert JobPool(s).list(now=114)[0]['status']=='expired'


def workspace():
    return {'profile':{'name':'Alex','email':'a@example.test','role':'Intern','skills':['Python'],'experience_years':0.0,'locations':['Hyderabad'],'verified':True},'search':{'search_term':'software intern','location':'Hyderabad'},'collection_enabled':True,'interval_seconds':300,'prepare_applications':True}


def test_collection_is_scheduled_and_creates_pool_assessment(tmp_path, monkeypatch):
    store = Store('sqlite:///' + str(tmp_path / 'pool.db'))
    pool = JobPool(store)
    settings = workspace()
    settings['search']['sites'] = ['remotive']
    pool.save_workspace(settings, user_id='candidate')
    pool.observe([job()])
    board_job = job().model_copy(update={
        'id': 'board', 'source': 'remotive', 'url': 'https://remotive.com/jobs/example',
    })
    calls = []

    async def search(server, tool, args):
        calls.append(args)
        assert (server, tool) == ('jobs', 'search_jobspy')
        assert args['search']['sites'] == ['remotive']
        assert args['search']['location'] == 'Hyderabad'
        return {'jobs': [board_job.model_dump()], 'source_errors': {'remotive': 'Partial results'}}

    monkeypatch.setattr('careerpilot.pool_service.call_tool', search)
    asyncio.run(collect_once(store, 'candidate'))
    asyncio.run(collect_once(store, 'candidate'))
    assert len(calls) == 1
    runs = store.list_runs('candidate')
    assert len(runs) == 1
    assert runs[0]['request']['source'] == 'pool'
    assert {item['id'] for item in store.get_kind(runs[0]['id'], 'jobs')[0]['jobs']} == {'j', 'board'}
    assert pool.settings('candidate')['next_collection'] > runs[0]['created']
    assert 'remotive' in pool.settings('candidate')['error']
    scope = pool.workspace_scope('candidate')
    rows = pool.public_offers(scope=scope)
    offer = next(row for row in rows if row['payload']['id'] == 'board')
    assert pool.public_description(offer['id'], scope=scope) == board_job.description
    with pytest.raises(KeyError):
        pool.public_description(offer['id'])
    settings['search']['sites'] = ['jobicy']
    pool.save_workspace(settings, user_id='candidate')
    assert [row['payload']['id'] for row in pool.public_offers(scope=pool.workspace_scope('candidate'))] == ['j']


def test_source_failure_keeps_pool_and_schedules_retry(tmp_path, monkeypatch):
    store = Store('sqlite:///' + str(tmp_path / 'pool.db'))
    pool = JobPool(store)
    pool.observe([job()])
    calls = []
    async def fail():
        calls.append(True)
        return [], {'test': 'unavailable'}
    monkeypatch.setattr('careerpilot.official_careers.collect_official_jobs', fail)
    with pytest.raises(RuntimeError, match='could not be fetched'):
        asyncio.run(refresh_official_pool(pool))
    asyncio.run(refresh_official_pool(pool))
    assert len(calls) == 1
    assert len(pool.public_offers()) == 1


def test_expired_offer_is_not_opened_and_queue_is_deduplicated(tmp_path):
    s=Store('sqlite:///'+str(tmp_path/'pool.db'));p=JobPool(s);run=s.create_run({}, user_id='candidate')
    match = Match(job_id='j', score=90, eligibility='eligible', matched_skills=[],
                  missing_skills=[], reasons=[], evidence_refs=[])
    s.put(run, 'matches', MatchBatch(matches=[match]).model_dump(), 'test')
    s.put(run, 'official-postings', {'j': {'status': 'official_posting_found', 'url': job().url}}, 'test')
    s.put(run,'jobs',JobBatch(jobs=[job()]).model_dump(),'test');p.observe([job()])
    assert p.enqueue(run,'j','alex@example.test')
    assert not p.enqueue(run,'j','alex@example.test')
    async def verify(url):return 'expired'
    asyncio.run(prepare_next(s,SimpleNamespace(),verify))
    assert p.applications()[0]['status']=='expired'
    assert p.list()[0]['status']=='expired'
    assert p.pending() is None


def test_workspace_api_persists_candidate_projects_and_answers(account_client):
    client, store, _ = account_client
    body=workspace()
    body['candidate_evidence']={'resume_text':'Candidate resume','projects':[{'name':'API project','description':'Built REST endpoints','technologies':['Python']}],
        'education':['BTech CSE'],'experience':['Internship'],'confirmed_facts':{'Available start date':'January 2027'},'verified':True}
    assert client.put('/api/workspace',json=body).status_code==200
    saved=client.get('/api/workspace').json()
    assert saved['payload']['candidate_evidence']['projects'][0]['name']=='API project'
    assert saved['payload']['candidate_evidence']['confirmed_facts']['Available start date']=='January 2027'
    assert client.get('/api/offers').json()=={'offers':[],'applications':[]}
    assert store.list_runs()==[]  # Saving data schedules background work; it does not search in the request.


def test_ready_application_reopens_after_browser_restart(account_client, monkeypatch):
    from careerpilot.api import app

    client, store, owner = account_client
    listing = job()
    run = store.create_run({}, user_id=owner, initial_artifacts=[
        ('jobs', JobBatch(jobs=[listing]).model_dump(), 'test'),
        ('official-postings', {listing.id: {
            'status': 'official_posting_found', 'url': listing.url,
        }}, 'test'),
    ])
    pool = JobPool(store)
    pool.enqueue(run, listing.id, 'candidate@example.test')
    queued = pool.applications(owner)[0]
    pool.outcome(queued['id'], 'ready', {'session_id': 'stopped-session'})

    async def open_form(run_id, url):
        assert (run_id, url) == (run, listing.url)
        return {'session_id': 'new-session'}

    form = {'can_submit': False, 'findings': [{'code': 'login_required'}]}

    async def start_form(run_id, session_id):
        assert (run_id, session_id) == (run, 'new-session')
        return form

    monkeypatch.setattr(app.state, 'browser', SimpleNamespace(
        lock=asyncio.Lock(), has_active_session=lambda *_: False,
        open=open_form, start_application=start_form,
    ), raising=False)
    response = client.post('/api/browser/continue', json={'run_id': run, 'session_id': 'stopped-session'})
    assert response.status_code == 200
    assert response.json() == {**form, 'session_id': 'new-session'}
    saved = pool.applications(owner)[0]
    assert saved['status'] == 'needs_input'
    assert saved['result']['session_id'] == 'new-session'
    assert store.application_list(run) == []
